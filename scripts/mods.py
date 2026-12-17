#!/usr/bin/env python3
"""Server rules as changes to the game's own source data (one source of truth).

The game's rules live in data/gamedata/*.lua. The server's cloud/data/*.xml
are GENERATED from them by the game's own tool (DedicatedServer.exe
-prepareSharedData), and the client reads the same lua directly. So every
change is made in the lua (or in server-only config), the server regenerates
its xml from it, and players apply the very same lua changes: server and
client can no longer disagree.

Usage:
    mods.py server <game folder> [--client-mods]
                                   server-decided lua + server-only config
                                   (cloud/data), on a CLEAN copy of the game
                                   (./sc.sh mods does it). --client-mods also
                                   changes what the client checks itself
                                   (crafting, storage limits, caps): then
                                   every player must run "mods.py client"
    mods.py client [game folder]   lua only, on a player's PC; keeps <file>.orig
                                   and always starts from it
    mods.py client [game folder] restore
    mods.py fingerprint <game folder>
                                   hash of the patched lua files: must be the
                                   same on the server and on every client

Without a folder, "client" searches your home folder for the game.
"""
import hashlib
import os
import re
import shutil
import sys

ENC = "latin-1"          # byte-exact round trip (files are cp1251 / CRLF)
MAX_STOCK = 2_000_000_000  # below int32 max (2147483647): room for loot on top
START, END = "2026-12-15T00:00:00Z", "2030-12-31T00:00:00Z"


# ------------------------------------------------------------------ helpers

def sub(text, pattern, repl, name, expect_min=1, flags=0):
    text, n = re.subn(pattern, repl, text, flags=flags)
    if n < expect_min:
        sys.exit(f"mods: '{name}' matched {n} time(s), expected >= {expect_min}: "
                 "the game files changed, update scripts/mods.py")
    print(f"  {name}: {n}")
    return text


# Each lua change: (relative path under data/gamedata, function(text) -> text)

def craft(t):
    # every recipe known, no requirements, every ingredient (credits or
    # material) costs 1: the game's data check rejects a count of 0
    t = sub(t, r"(\.craft_ingredients\[\d+\]\['count'\]=)\d+", r"\g<1>1", "craft costs 1")
    t = sub(t, r"^Def\.[A-Za-z0-9_]+\.required_(?:ship|node)=.*\r?\n", "", "craft requirements",
            flags=re.M)
    t = re.sub(r"^Def\.[A-Za-z0-9_]+\.is_default=.*\r?\n", "", t, flags=re.M)
    t = sub(t, r"^(Def\.([A-Za-z0-9_]+)\.is_blueprint=true(\r?\n))", r"\1Def.\2.is_default=true\3",
            "craft recipes unlocked", flags=re.M)
    return t


def ship_parts(t):
    return sub(t, r'(resource\s*=\s*"[^"]+"\s*,\s*amount\s*=\s*)\d+', r"\g<1>1", "ship parts 1")


def stock(t):
    return sub(t, r"(player_stock_limit\s*=\s*)\d+", rf"\g<1>{MAX_STOCK}", "material limits")


def caps(t):
    t = sub(t, r"(ai\.credits_cap\s*=\s*)\d+", r"\g<1>2000000000", "credits cap")
    t = sub(t, r"(ai\.tokens_cap\s*=\s*)\d+", r"\g<1>1000000", "tokens cap")
    t = sub(t, r"(ai\.event_credits_cap\s*=\s*)\d+", r"\g<1>100000", "event credits cap")
    return t


def zones(t):
    # a sector conflict every hour in every zone ...
    return sub(t, r"(\.conflictIntervalLong\s*=\s*)[^\r\n]+", r"\g<1>3600", "conflict every hour")


def universe(t):
    # ... lasting 55 of its 60 minutes (minutes, see the comment in the file)
    return sub(t, r"(conflictDurationTime\s*=\s*)\d+", r"\g<1>55", "conflict 55 min")


# The client checks these itself (crafting, ship parts, storage limits,
# currency caps): changing them requires every player to run
# "mods.py client". Off unless --client-mods is given.
LUA_CLIENT = [
    (os.path.join("def", "ex", "craft.lua"), craft),
    (os.path.join("shared", "ship_craft_ext.lua"), ship_parts),
    (os.path.join("def", "ex", "prices_tradegoods.lua"), stock),
    (os.path.join("def", "objects", "craft_base.lua"), stock),
    (os.path.join("shared", "reputation.lua"), caps),
]
# The client reads these too (conflict schedule shown in the game): also
# only with --client-mods, so by default the server's lua is the client's.
LUA_CLIENT += [
    (os.path.join("def", "ex", "zones.lua"), zones),
    (os.path.join("shared", "universe.lua"), universe),
]
LUA_SERVER = []
LUA = LUA_SERVER + LUA_CLIENT


# Server-only config (cloud/data, not generated, players never read it)

def platform(t):
    R = ",".join(["3"] * 18)
    t = sub(t, r'(cvars\.rate_(?:exp|cred)\s*=\s*)"[0-9,]+"', rf'\1"{R}"', "rates x3", 2)
    t = sub(t, r"(cvars\.sv_lootCommonPickChance\s*=\s*)[0-9.]+", r"\g<1>0.6", "loot common")
    t = sub(t, r"(cvars\.sv_overlootedRarePickChance\s*=\s*)[0-9.]+", r"\g<1>0.05", "loot rare")
    t = sub(t, r"(cvars\.sv_overlootedEpicPickChance\s*=\s*)[0-9.]+", r"\g<1>0.02", "loot epic")
    t = sub(t, r"(cvars\.sv_tokenCreditsDailyLimit\s*=\s*)\d+", r"\g<1>100000", "token limit")
    t = sub(t, r"(cvars\.quests_dbgLog\s*=\s*)\d+", r"\g<1>0", "quest debug log off")
    for var in ("event_custom", "creditsEventStart", "battlePassStart"):
        t = sub(t, rf'(local {var}\s*=\s*)"[^"]*"', rf'\1"{START}"', var)
    t = sub(t, r'(local creditsEventEnd\s*=\s*)"[^"]*"', rf'\1"{END}"', "creditsEventEnd")
    t = sub(t, r"local battlePassEndTable\s*=\s*\{[^\r\n]*",
            lambda m: re.sub(r'"\d{4}-[^"]*"', f'"{END}"', m.group(0)), "battle pass end")
    t = sub(t, r'(cvars\.store_battlePassUnlockLvlBtnStart\s*=\s*)"[^"]*"', rf'\1"{START}"',
            "battle pass unlock")
    t = sub(t, r'(cvars\.reward_eventGoldTimePeriod\s*=\s*)"[^"]*"', rf'\1"{START};{END}"',
            "event gold period")

    # spec ops: every mission always available (no 2 h rotation)
    def pve(m):
        block = m.group(0)
        rot = re.search(r"rotatingLevels\s*=\s*\{(.*?)\}", block, re.S).group(1)
        perm = re.search(r"permanentLevels\s*=\s*\{(.*?)\}", block, re.S).group(1)
        names = []
        for part in (perm, rot):
            for line in part.splitlines():
                mm = re.match(r'\s*"([^"]+)"', line)  # skips --commented lines
                if mm and mm.group(1) not in names:
                    names.append(mm.group(1))
        nl = "\r\n" if "\r\n" in block else "\n"
        body = "".join(f'\t\t\t"{n}",{nl}' for n in names)
        block = re.sub(r"rotatingLevels\s*=\s*\{.*?\}", "rotatingLevels = {}", block, flags=re.S)
        return re.sub(r"permanentLevels\s*=\s*\{.*?\}", f"permanentLevels ={nl}\t\t{{{nl}{body}\t\t}}",
                      block, flags=re.S)
    t = sub(t, r"local pveSchedule\s*=.*?MatchMaker_SetPveSchedule", pve, "spec ops permanent",
            flags=re.S)
    return t


def special_values(t):
    # battle slots: free and without a rank requirement
    return sub(t, r"<BattleSlotPrice[^>]*/>", '<BattleSlotPrice goldCredits="0" accountRankReq="0" />',
               "battle slots free")


def loot(t):
    return sub(t, r'dropChance="([0-9.]+)"',
               lambda m: f'dropChance="{min(1.0, float(m.group(1)) * 3):.3f}"', "drop chance x3")


SERVER = [
    ("default_platform_config.lua", platform),
    ("special_values.xml", special_values),
    ("loot_tables.xml", loot),
]


# ------------------------------------------------------------------ actions

def rw(path, fn, base=None):
    with open(base or path, encoding=ENC, newline="") as f:
        text = f.read()
    text = fn(text)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding=ENC, newline="") as f:
        f.write(text)
    os.replace(tmp, path)  # new inode: never writes through a hard link


def find_game(start):
    for root, _dirs, files in os.walk(start):
        if "craft.lua" in files and root.replace("\\", "/").endswith("data/gamedata/def/ex"):
            return os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(root))))
    sys.exit(f"game not found under {start}; pass the game folder")


def fingerprint(game):
    h = hashlib.sha256()
    for rel, _fn in LUA:
        with open(os.path.join(game, "data", "gamedata", rel), "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:16]


def server(game, client_mods=False):
    gd = os.path.join(game, "data", "gamedata")
    for rel, fn in (LUA if client_mods else LUA_SERVER):
        print(rel)
        rw(os.path.join(gd, rel), fn)
    for rel, fn in SERVER:
        print(rel)
        rw(os.path.join(game, "cloud", "data", rel), fn)
    print(f"fingerprint {fingerprint(game)}")


def client(game, restore=False):
    gd = os.path.join(game, "data", "gamedata")
    for rel, fn in LUA:
        path = os.path.join(gd, rel)
        orig = path + ".orig"
        if restore:
            if os.path.exists(orig):
                shutil.copyfile(orig, path)
            continue
        if not os.path.exists(orig):
            shutil.copyfile(path, orig)
        print(rel)
        rw(path, fn, base=orig)
    if restore:
        print("original files restored")
    else:
        print(f"fingerprint {fingerprint(game)}  (must match the server's: ./sc.sh mods status)")
    print("Restart the game.")


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ("server", "client", "fingerprint"):
        print(__doc__)
        return 1
    mode, rest = a[0], a[1:]
    if mode == "server":
        server(rest[0], "--client-mods" in rest)
    elif mode == "fingerprint":
        print(fingerprint(rest[0]))
    else:
        restore = bool(rest) and rest[-1] == "restore"
        if restore:
            rest = rest[:-1]
        client(rest[0] if rest else find_game(os.path.expanduser("~")), restore)
    return 0


if __name__ == "__main__":
    sys.exit(main())
