#!/usr/bin/env python3
"""Free, unlocked crafting on the CLIENT side (players run this).

The client checks recipes against its own data/gamedata/def/ex/craft.lua
before asking the server, so after `./sc.sh shop freecraft` players must
patch their copy too, or the game still says materials are missing.

Usage:
    python3 client-freecraft.py [game folder]          patch
    python3 client-freecraft.py [game folder] restore  undo

Without a game folder it searches your home folder for the game.
The original file is kept as craft.lua.orig. Works on Linux and Windows.
"""
import os
import re
import shutil
import sys

REL = os.path.join("data", "gamedata", "def", "ex", "craft.lua")


def find_craft(start: str) -> str:
    direct = os.path.join(start, REL)
    if os.path.isfile(direct):
        return direct
    for root, dirs, files in os.walk(start):
        if "craft.lua" in files and root.replace("\\", "/").endswith("data/gamedata/def/ex"):
            return os.path.join(root, "craft.lua")
    sys.exit(f"craft.lua not found under {start}; pass the game folder")


def patch(path: str) -> None:
    orig = path + ".orig"
    if not os.path.exists(orig):
        shutil.copyfile(path, orig)
    with open(orig, encoding="utf-8", errors="surrogateescape") as f:
        lua = f.read()
    # Every ingredient (credits and materials) costs 0.
    lua, n = re.subn(r"(\.craft_ingredients\[\d+\]\['count'\]=)\d+", r"\g<1>0", lua)
    # No ship / research-node requirement.
    lua, r = re.subn(r"^Def\.[A-Za-z0-9_]+\.required_(?:ship|node)=.*\n", "", lua, flags=re.M)
    # Every blueprint is known by everyone.
    lua = re.sub(r"^Def\.[A-Za-z0-9_]+\.is_default=.*\n", "", lua, flags=re.M)
    lua, k = re.subn(r"^(Def\.([A-Za-z0-9_]+)\.is_blueprint=true\n)",
                     r"\1Def.\2.is_default=true\n", lua, flags=re.M)
    with open(path, "w", encoding="utf-8", errors="surrogateescape", newline="\n") as f:
        f.write(lua)
    print(f"{path}: {k} recipes unlocked, {n} costs set to 0, {r} requirements removed")


def restore(path: str) -> None:
    orig = path + ".orig"
    if not os.path.exists(orig):
        sys.exit("no craft.lua.orig: nothing to restore")
    shutil.copyfile(orig, path)
    print(f"{path}: original restored")


def main() -> int:
    args = sys.argv[1:]
    mode = "restore" if args and args[-1] == "restore" else "patch"
    if mode == "restore":
        args = args[:-1]
    path = find_craft(args[0] if args else os.path.expanduser("~"))
    patch(path) if mode == "patch" else restore(path)
    print("Restart the game.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
