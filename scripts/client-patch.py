#!/usr/bin/env python3
"""Make the CLIENT agree with the server (players run this on their PC).

The client checks crafting, ship assembly and material limits against its
own data/gamedata files before it asks the server. When the server changes
those rules (./sc.sh shop freecraft, ./sc.sh shop caps), the client still
uses the old ones: "missing materials", "storage full", and so on. This
script applies the same changes to the client's files.

Usage:
    python3 client-patch.py [game folder] [--caps N] [--no-freecraft]
    python3 client-patch.py [game folder] restore

    --caps N        material storage limits x N (default 100, like
                    ./sc.sh shop caps); --caps 1 keeps the originals
    --no-freecraft  keep the original recipes

Without a game folder it searches your home folder for the game.
Every changed file is kept as <file>.orig; the patch is always applied to
the .orig copy, so running it again never stacks changes. Restart the game
afterwards. Works on Linux and Windows.
"""
import os
import re
import shutil
import sys

GAMEDATA = os.path.join("data", "gamedata")
CRAFT = os.path.join("def", "ex", "craft.lua")
SHIP_CRAFT = os.path.join("shared", "ship_craft_ext.lua")
STOCK = [os.path.join("def", "ex", "prices_tradegoods.lua"),
         os.path.join("def", "objects", "craft_base.lua")]
ALL = [CRAFT, SHIP_CRAFT] + STOCK
MAX_INT = 2_000_000_000


def find_gamedata(start: str) -> str:
    direct = os.path.join(start, GAMEDATA)
    if os.path.isfile(os.path.join(direct, CRAFT)):
        return direct
    for root, _dirs, files in os.walk(start):
        if "craft.lua" in files and root.replace("\\", "/").endswith("data/gamedata/def/ex"):
            return os.path.dirname(os.path.dirname(root))
    sys.exit(f"game data not found under {start}; pass the game folder")


def read_orig(path: str) -> str:
    orig = path + ".orig"
    if not os.path.exists(orig):
        shutil.copyfile(path, orig)
    with open(orig, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


def write(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(text)


def freecraft(gd: str) -> None:
    path = os.path.join(gd, CRAFT)
    lua = read_orig(path)
    # Every ingredient (credits and materials) costs 0.
    lua, n = re.subn(r"(\.craft_ingredients\[\d+\]\['count'\]=)\d+", r"\g<1>0", lua)
    # No ship / research-node requirement.
    lua, r = re.subn(r"^Def\.[A-Za-z0-9_]+\.required_(?:ship|node)=.*\r?\n", "", lua, flags=re.M)
    # Every blueprint is known by everyone.
    lua = re.sub(r"^Def\.[A-Za-z0-9_]+\.is_default=.*\r?\n", "", lua, flags=re.M)
    lua, k = re.subn(r"^(Def\.([A-Za-z0-9_]+)\.is_blueprint=true(\r?\n))",
                     r"\1Def.\2.is_default=true\3", lua, flags=re.M)
    write(path, lua)
    print(f"craft.lua: {k} recipes unlocked, {n} costs set to 0, {r} requirements removed")

    # Ship assembly from parts (ship_part_craft_*): 0 parts needed.
    path = os.path.join(gd, SHIP_CRAFT)
    lua = read_orig(path)
    lua, p = re.subn(r'(resource\s*=\s*"[^"]+"\s*,\s*amount\s*=\s*)\d+', r"\g<1>0", lua)
    write(path, lua)
    print(f"ship_craft_ext.lua: {p} ship part costs set to 0")


def caps(gd: str, factor: int) -> None:
    total = 0
    for rel in STOCK:
        path = os.path.join(gd, rel)
        lua = read_orig(path)

        def mult(m: re.Match) -> str:
            return m.group(1) + str(min(int(m.group(2)) * factor, MAX_INT))

        lua, n = re.subn(r"(player_stock_limit\s*=\s*)(\d+)", mult, lua)
        write(path, lua)
        total += n
    print(f"material limits x{factor}: {total} value(s)")


def restore(gd: str) -> None:
    n = 0
    for rel in ALL:
        path = os.path.join(gd, rel)
        if os.path.exists(path + ".orig"):
            shutil.copyfile(path + ".orig", path)
            n += 1
    print(f"{n} original file(s) restored")


def main() -> int:
    args = sys.argv[1:]
    factor, free = 100, True
    if "--caps" in args:
        i = args.index("--caps")
        factor = int(args[i + 1])
        del args[i:i + 2]
    if "--no-freecraft" in args:
        args.remove("--no-freecraft")
        free = False
    mode = "restore" if args and args[-1] == "restore" else "patch"
    if mode == "restore":
        args = args[:-1]
    gd = find_gamedata(args[0] if args else os.path.expanduser("~"))
    print(f"game data: {gd}")
    if mode == "restore":
        restore(gd)
    else:
        restore(gd)  # start from the originals every time
        if free:
            freecraft(gd)
        if factor != 1:
            caps(gd, factor)
    print("Restart the game.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
