#!/usr/bin/env python3
"""Refuse an app that must not be released: check_package.py <app>

It may carry nothing of a game and no path of the machine that built it, and
every program in it has to run on the oldest macOS the app promises."""

from pathlib import Path
import plistlib
import re
import subprocess
import sys

GAME_FILES = re.compile(r"\.(exe|dll|asi|flt|pak|bik|iso|sav|asm)$", re.I)
HOME = re.compile(rb"/Users/[A-Za-z0-9._-]+/[ -~]*")
PROGRAM = (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")
TRANSLATED = b"recomp_func_addrs"  # the table of a translation that was linked in


def version(text):
    return tuple(int(part) for part in text.split("."))


def problems(app):
    oldest = plistlib.loads((app / "Contents/Info.plist").read_bytes())["LSMinimumSystemVersion"]
    for path in sorted(app.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        name, data = path.relative_to(app), path.read_bytes()
        if GAME_FILES.search(path.name) or path.name == "symbols.json" or data[:2] == b"MZ":
            yield "%s: a game's file" % name
        if data[:4] in PROGRAM:
            shown = subprocess.run(["otool", "-l", str(path)], check=True, capture_output=True, text=True).stdout
            for needed in re.findall(r"minos (\S+)", shown):
                if version(needed) > version(oldest):
                    yield "%s: needs macOS %s, the app promises %s" % (name, needed, oldest)
            if TRANSLATED in data:
                yield "%s: a translated game" % name
        if "builder" not in name.parts or "tools" not in name.parts:  # those are other projects', pinned by SHA-256
            found = HOME.search(data)
            if found:
                yield "%s: a path of the building machine: %s" % (name, found.group().decode()[:120])


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    found = list(problems(Path(sys.argv[1])))
    print("\n".join(found) or "Fit for release: nothing of a game, nothing of the building machine, macOS as promised")
    raise SystemExit(bool(found))


if __name__ == "__main__":
    main()
