#!/usr/bin/env python3
"""Shop prices and crafting materials (cloud/data/store.xml).

Usage (inside the server container, game mounted at /opt/sc):
    store-tool.py cheap [price]   every shop price (credits and GS) above
                                  <price> becomes <price> (default 1);
                                  ships only if premium or craftable
    store-tool.py restore         original prices (store.xml.orig)
    store-tool.py caps <factor>   multiply every material's per-player
                                  stock limit (playerStockLimit)
    store-tool.py resources       print every crafting material and its
                                  per-player limit as a JS object, for
                                  scripts/max-resources.js (recipe parts
                                  without a limit: 1000)
    store-tool.py freecraft       every crafting recipe is known by everyone,
                                  has no ship/research requirement and costs
                                  0 (credits and materials); ship recraft 0
    store-tool.py synergy         print {ship: [max level, exp]} for
                                  scripts/max-progress.js

The original file is kept as store.xml.orig. Restart the server after
changing prices; the client still shows its own (old) prices, the server
charges the new ones.
"""
import os
import re
import shutil
import sys

EXTRA_AMOUNT = 1000
DATA = os.environ.get("SC_DATA", "/opt/sc/cloud/data")
PROGRESSION = os.environ.get(
    "SC_PROGRESSION", "/opt/sc/data/gamedata/shared/vessel_grades_progression.lua")
STORE = os.path.join(DATA, "store.xml")
ORIG = STORE + ".orig"

PRICE_ATTRS = ("price", "basePrice", "premiumPrice", "basePremiumPrice")


def cheap(limit: int) -> None:
    if not os.path.exists(ORIG):
        shutil.copyfile(STORE, ORIG)
    with open(STORE, encoding="utf-8") as f:
        store = f.read()
    changed = 0
    # Regular ships keep their price; premium and craftable ones get cheap.
    keep = set()
    for attrs in re.findall(r"<Vessel\s+([^>]*)>", store):
        a = dict(re.findall(r'(\w+)="([^"]*)"', attrs))
        if a.get("isPremium") != "1" and a.get("craftable") != "1":
            keep.add(a.get("defName"))

    def fix_item(m: re.Match) -> str:
        nonlocal changed
        tag = m.group(0)
        name = re.search(r'\sdefName="([^"]+)"', tag)
        if name and name.group(1) in keep:
            return tag
        for attr in PRICE_ATTRS:
            def lower(a: re.Match) -> str:
                nonlocal changed
                value = int(a.group(2))
                if value > limit:
                    changed += 1
                    return f'{a.group(1)}"{limit}"'
                return a.group(0)
            tag = re.sub(rf'(\s{attr}=)"(\d+)"', lower, tag)
        return tag

    store = re.sub(r"<Item\s[^>]*>", fix_item, store)

    def fix_node(m: re.Match) -> str:
        nonlocal changed
        tag = m.group(0)
        for attr in ("credits", "exp"):
            def lower(a: re.Match) -> str:
                nonlocal changed
                if int(a.group(2)) > limit:
                    changed += 1
                    return f'{a.group(1)}"{limit}"'
                return a.group(0)
            tag = re.sub(rf'(\s{attr}=)"(\d+)"', lower, tag)
        return tag

    # Evolution-ship upgrade nodes.
    store = re.sub(r"<NodePrice\s[^>]*>", fix_node, store)
    with open(STORE, "w", encoding="utf-8") as f:
        f.write(store)
    print(f"store.xml: {changed} price(s) set to {limit}")


def caps(factor: int) -> None:
    if not os.path.exists(ORIG):
        shutil.copyfile(STORE, ORIG)
    with open(STORE, encoding="utf-8") as f:
        store = f.read()
    with open(ORIG, encoding="utf-8") as f:
        original = dict(re.findall(
            r'<Resource\s+defName="([^"]+)"[^>]*\splayerStockLimit="(\d+)"', f.read()))
    n = 0

    def raise_cap(m: re.Match) -> str:
        nonlocal n
        tag = m.group(0)
        name = re.search(r'defName="([^"]+)"', tag)
        base = original.get(name.group(1)) if name else None
        if base is None:
            return tag
        n += 1
        new = min(int(base) * factor, 2_000_000_000)
        return re.sub(r'(\splayerStockLimit=)"\d+"', rf'\1"{new}"', tag)

    store = re.sub(r"<Resource\s[^>]*>", raise_cap, store)
    with open(STORE, "w", encoding="utf-8") as f:
        f.write(store)
    print(f"store.xml: {n} material limit(s) = original x{factor}")


def synergy() -> None:
    with open(PROGRESSION, encoding="utf-8", errors="replace") as f:
        lua = f.read()
    max_level = [int(x) for x in re.findall(
        r"(\d+)\s*,", re.search(r"VesselMaxLevel\s*=\s*\{(.*?)\}", lua, re.S).group(1))]
    exp_block = re.search(r"VesselExpPerLevel\s*=\s*\{(.*?)\n\}", lua, re.S).group(1)
    exp_rows = [[int(x) for x in re.findall(r"\d+", row)]
                for row in re.findall(r"\{([^{}]*)\}", exp_block)]
    with open(STORE, encoding="utf-8", errors="replace") as f:
        store = f.read()
    out = {}
    for attrs in re.findall(r"<Vessel\s+([^>]*)>", store):
        a = dict(re.findall(r'(\w+)="([^"]*)"', attrs))
        rank = int(a.get("rank", "0") or 0)
        if not 1 <= rank <= len(max_level):
            continue
        level = max_level[rank - 1]
        row = exp_rows[rank - 1] if rank <= len(exp_rows) else []
        out[a["defName"]] = [level, sum(row[: level - 1])]
    print("{" + ",".join(f'"{k}":[{v[0]},{v[1]}]' for k, v in sorted(out.items())) + "}")


def freecraft() -> None:
    if not os.path.exists(ORIG):
        shutil.copyfile(STORE, ORIG)
    with open(STORE, encoding="utf-8") as f:
        store = f.read()
    store, n = re.subn(r'(<Ingr\s[^>]*\scount=)"\d+"', r'\1"0"', store)
    # Ship recipes built from parts: <Ingr resource=".." amount=".."/>
    store, n2 = re.subn(r'(<Ingr\s[^>]*\samount=)"\d+"', r'\1"0"', store)
    n += n2
    store, m = re.subn(r'(\srecraft(?:Credits|Gold)=)"\d+"', r'\1"0"', store)

    def unlock(bp: re.Match) -> str:
        tag = re.sub(r'\s(?:requiredShip|requiredNode|isDefault)="[^"]*"', "", bp.group(0))
        return tag.replace("<Blueprint ", '<Blueprint isDefault="1" ', 1)

    store, k = re.subn(r"<Blueprint\s[^>]*>", unlock, store)
    with open(STORE, "w", encoding="utf-8") as f:
        f.write(store)
    print(f"store.xml: {k} recipe(s) unlocked, {n} ingredient(s) and {m} recraft cost(s) set to 0")


def restore() -> None:
    if not os.path.exists(ORIG):
        sys.exit("no store.xml.orig: prices were never changed")
    shutil.copyfile(ORIG, STORE)
    print("store.xml: original prices restored")


def resources() -> None:
    with open(STORE, encoding="utf-8", errors="replace") as f:
        store = f.read()
    # Generic parts used by recipes (ship_part_craft_*, cabins...) have no
    # limit in store.xml: give them EXTRA_AMOUNT.
    used = set(re.findall(r'<Ingr\s[^>]*resource="([^"]+)"', store))
    out = {}
    for attrs in re.findall(r"<Resource\s+([^>]*)>", store):
        a = dict(re.findall(r'(\w+)="([^"]*)"', attrs))
        name = a.get("defName", "")
        # Ship-specific parts assemble into ships; ships: ./sc.sh ships.
        if not name or "partOf" in a:
            continue
        limit = a.get("playerStockLimit") or a.get("maxAmount")
        if limit and limit.isdigit():
            out[name] = int(limit)
        elif name in used:
            out[name] = EXTRA_AMOUNT
    print("{" + ",".join(f'"{k}":{v}' for k, v in sorted(out.items())) + "}")


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "cheap":
        cheap(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    elif mode == "restore":
        restore()
    elif mode == "caps":
        caps(int(sys.argv[2]) if len(sys.argv) > 2 else 100)
    elif mode == "resources":
        resources()
    elif mode == "freecraft":
        freecraft()
    elif mode == "synergy":
        synergy()
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
