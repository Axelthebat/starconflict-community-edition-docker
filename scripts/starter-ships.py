#!/usr/bin/env python3
"""Set which ships new accounts get in cloud/data/starter_pack.xml.

Usage (inside the server container, game mounted at /opt/sc):
    starter-ships.py all       every player ship of this game build
    starter-ships.py default   only the original starter ship(s)
    starter-ships.py list      print the player ships as a JS array (for give-ships.js)

Player ships come from the <Vessel> entries of cloud/data/store.xml:
- regular ships: "Ship_Race<N>_<class>_T<tier>..." ("_part" entries are parts);
- evolution lines (premium "ST", Ellydium "Race5", Salyut, Helicon, UFO...):
  named "..._Rank<N>[_ROLE]"; only the first (lowest rank) ship of each line
  is given, the rest is reached by evolving in game. Numeric suffixes such as
  "_Rank10_7" are evolution branches and are skipped too.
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
    vessels = [dict(re.findall(r'(\w+)="([^"]*)"', a))
               for a in re.findall(r"<Vessel\s+([^>]*)>", store)]
    ships = set()
    first_of_line: dict[str, tuple[int, str]] = {}
    for v in vessels:
        name = v.get("defName", "")
        if "_part" in name:
            continue
        if PLAYER_SHIP.match(name):
            ships.add(name)
            continue
        if not re.search(r"_Rank\d+", name):
            continue  # bots and special entries
        if "evolutionMax" not in v:
            continue  # only the base ship of an evolution line can be given
        line = re.sub(r"_Rank\d+", "", name)
        if re.search(r"_\d+$", line):
            continue  # evolution branch, reached in game
        rank = int(v.get("rank", "99") or 99)
        if line not in first_of_line or rank < first_of_line[line][0]:
            first_of_line[line] = (rank, name)
    ships |= {name for _, name in first_of_line.values()}
    if not ships:
        sys.exit("no player ships found in store.xml")
    return sorted(ships)


def ranked(ships: list[str]) -> list[str]:
    with open(STORE, encoding="utf-8", errors="replace") as f:
        store = f.read()
    info = {}
    for attrs in re.findall(r"<Vessel\s+([^>]*)>", store):
        a = dict(re.findall(r'(\w+)="([^"]*)"', attrs))
        info[a.get("defName", "")] = a

    def score(name: str):
        v = info.get(name, {})
        return (v.get("craftable") == "1", v.get("isPremium") == "1", "_Rank" in name,
                int(v.get("tier", 0) or 0), int(v.get("rank", 0) or 0))
    return sorted(ships, key=score, reverse=True)


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "list":
        # Best ships first (crafted, premium, evolution, tier, rank), because
        # accounts are capped at 250 ships (see give-ships.js).
        print("[" + ",".join(f'"{n}"' for n in ranked(player_ships())) + "]")
        return 0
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
        extra = [s for s in ranked(player_ships()) if s not in have]
        lines += [f'<Vessel defName="{s}" />' for s in extra[: 250 - len(lines)]]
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
