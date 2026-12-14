#!/usr/bin/env python3
"""Set which ships new accounts get in cloud/data/starter_pack.xml.

Usage (inside the server container, game mounted at /opt/sc):
    starter-ships.py all       every player ship of this game build
    starter-ships.py default   only the original starter ship(s)

Player ships are the <Vessel defName="Ship_Race<N>_..."> entries of
cloud/data/store.xml (bots use other names, "_part" entries are parts).
The <StarterPack> attributes (credits, goldCredits, ...) are kept.
"""
import os
import re
import sys

DATA = os.environ.get("SC_DATA", "/opt/sc/cloud/data")
STORE = os.path.join(DATA, "store.xml")
PACK = os.path.join(DATA, "starter_pack.xml")
ORIG = PACK + ".orig"

PLAYER_SHIP = re.compile(r"^Ship_Race\d+_[A-Za-z]+_T\d+")


def player_ships() -> list[str]:
    with open(STORE, encoding="utf-8", errors="replace") as f:
        store = f.read()
    names = re.findall(r'<Vessel\s+defName="([^"]+)"', store)
    ships = sorted({n for n in names if PLAYER_SHIP.match(n) and "_part" not in n})
    if not ships:
        sys.exit("no player ships found in store.xml")
    return ships


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in ("all", "default"):
        print(__doc__)
        return 1
    if not os.path.exists(ORIG):
        with open(PACK, encoding="utf-8") as src, open(ORIG, "w", encoding="utf-8") as dst:
            dst.write(src.read())
    with open(PACK, encoding="utf-8") as f:
        pack = f.read()
    with open(ORIG, encoding="utf-8") as f:
        original = f.read()

    head = re.search(r"<StarterPack\b[^>]*>", pack)
    if not head:
        sys.exit("no <StarterPack> element in " + PACK)
    # Ships from the original pack keep their attributes (battle slot).
    default = re.findall(r"<Vessel\b[^>]*/>", original)
    lines = list(default)
    if mode == "all":
        have = set(re.findall(r'defName="([^"]+)"', " ".join(default)))
        lines += [f'<Vessel defName="{s}" />' for s in player_ships() if s not in have]
    # Keep non-ship entries (e.g. <Resource>) of the current pack.
    others = re.findall(r"<(?!Vessel\b|/?StarterPack\b|\?xml)[^>]*/>", pack)

    body = "\n".join("  " + x for x in lines + others)
    out = f'<?xml version="1.0"?>\n{head.group(0)}\n{body}\n</StarterPack>\n'
    with open(PACK, "w", encoding="utf-8") as f:
        f.write(out)
    print(f"starter_pack.xml: {len(lines)} ship(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
