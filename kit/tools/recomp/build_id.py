#!/usr/bin/env python3
"""Identify a build of the translated game by everything that determines it.

    tools/recomp/build_id.py --game-dir /abs/path/to/<game> [--translation]

Two hashes. The translation id covers what the generated C is made from: the
translator, the game's address manifests and what game.toml tells them (the
game's own files are pinned there by SHA-256). The build id adds what the C is
compiled with: the runtime's headers and the compiler's flags. A host carries
the build id it was made for and loads only a game library that carries the
same one. Both are computed from tracked files alone."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

KIT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KIT / "tools"))
import game_config  # noqa: E402

TRANSLATOR = ("tools/recomp/translate.py", "builder/listings.py")
ABI = ("runtime/x86.h", "runtime/intrinsics.h", "runtime/seh.h", "runtime/thunks.h", "runtime/discovery.h",
       "runtime/interp.h", "runtime/game_image.h", "runtime/game_image.c", "builder/compiler.py")
# Where files are and what a player sees do not change the game's code.
PRESENTATION = ("name", "short_name", "app_name", "bundle_id", "library", "developer_exe", "guest_root", "windows_version")
PLACES = ("path", "listings_path", "listings")


def digest(parts):
    """Hash (label, bytes) pairs; lengths keep neighbours from running together."""
    h = hashlib.sha256()
    for label, data in parts:
        h.update(("%s\0%d\0" % (label, len(data))).encode())
        h.update(data)
    return h.hexdigest()[:16]


def game_files(game_dir, cfg):
    """The game repository's files that shape the generated C, or replace parts of it."""
    native = cfg["translate"].get("native", {})
    named = [cfg["translate"].get("globals", "globals.toml"), cfg["translate"].get("overrides"),
             native.get("header"), *native.get("sources", ())]
    return [game_dir / name for name in named if name] + sorted((game_dir / "manifest").glob("*.tsv"))


def translation_id(game_dir):
    """Changes when the generated C has to be generated again."""
    game_dir = Path(game_dir)
    cfg = game_config.load(game_dir)
    code = {"game": {k: v for k, v in cfg["game"].items() if k not in PRESENTATION},
            "translate": {k: v for k, v in cfg["translate"].items() if k not in PLACES},
            "modules": [{k: v for k, v in m.items() if k not in PLACES} for m in cfg["aux_modules"]]}
    parts = [("config", json.dumps(code, sort_keys=True).encode())]
    parts += [(name, (KIT / name).read_bytes()) for name in TRANSLATOR]
    parts += [(f.relative_to(game_dir).as_posix(), f.read_bytes()) for f in game_files(game_dir, cfg)]
    return digest(parts)


def build_id(game_dir):
    """Changes when a built game library no longer fits the host."""
    parts = [("translation", translation_id(game_dir).encode())]
    return digest(parts + [(name, (KIT / name).read_bytes()) for name in ABI])


def inputs(game_dir):
    """Every file the build id depends on."""
    game_dir = Path(game_dir)
    return [game_dir / "game.toml", *game_files(game_dir, game_config.load(game_dir)),
            KIT / "tools/game_config.py", *(KIT / n for n in TRANSLATOR + ABI)]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game-dir", type=Path, required=True)
    parser.add_argument("--translation", action="store_true", help="print the translation id instead")
    parser.add_argument("--inputs", action="store_true", help="also print the files it depends on, one per line")
    args = parser.parse_args()
    print(translation_id(args.game_dir) if args.translation else build_id(args.game_dir))
    if args.inputs:
        print("\n".join(str(p) for p in inputs(args.game_dir)))


if __name__ == "__main__":
    main()
