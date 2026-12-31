#!/usr/bin/env python3
"""Export a legal, address-only function boundary manifest from Ghidra listings.

    .venv/bin/python tools/export_manifest.py

Reads the local (git-ignored) Ghidra listings in analysis/decompiled/ together
with the local PE images to compute exact [start, end) byte intervals for each
function, and writes them to manifest/<module>.tsv.

The manifest contains ONLY hex virtual address intervals and the expected
executable SHA-256 — no game bytes, no opcodes, no mnemonics, no strings, and
no decompiled code. End users feed manifest/*.tsv and their own legal copy of
the game into tools/disasm_manifest.py to build without installing Ghidra.
"""

import hashlib
import importlib.util
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "kit"
MANIFEST_DIR = ROOT / "manifest"

ADDR_RE = re.compile(r"^([0-9a-fA-F]{8})\s+")


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def module_list(cfg):
    out = [(cfg["game"]["executable"], cfg["developer_exe_path"], cfg["listings_path"], cfg["game"]["sha256"])]
    for m in cfg.get("aux_modules", []):
        out.append((m["name"], m["path"], m["listings_path"], m["sha256"]))
    return out


def export_one(name, binary_path, listings_path, expected_sha, translate_mod):
    if not binary_path.is_file():
        sys.exit(f"Missing binary: {binary_path}")
    sha = hashlib.sha256(binary_path.read_bytes()).hexdigest()
    if sha != expected_sha:
        sys.exit(f"{binary_path}: SHA-256 {sha} != expected {expected_sha}")
    tsv = listings_path / "functions.tsv"
    if not tsv.is_file():
        sys.exit(f"Missing Ghidra listing index: {tsv}")

    img = translate_mod.Image(str(binary_path))
    md = img.md
    if md is None:
        sys.exit("Capstone is required (pip install -r kit/requirements-dev.txt)")
    md.detail = False

    rows = [l.rstrip("\n").split("\t") for l in tsv.read_text().splitlines()][1:]
    entries = []
    skipped = 0
    for row in rows:
        entry = int(row[0], 16)
        asm_path = listings_path / "functions" / f"{entry:08x}.asm"
        if not asm_path.is_file() or asm_path.stat().st_size == 0:
            skipped += 1
            continue
        addrs = []
        for line in asm_path.read_text().splitlines():
            m = ADDR_RE.match(line)
            if m:
                parts = line.split(None, 2)
                addrs.append((int(m.group(1), 16), parts[1] if len(parts) > 1 else ""))
        if not addrs:
            skipped += 1
            continue
        addrs.sort()
        ranges = []
        for idx, (va, gmnem) in enumerate(addrs):
            if not (img.base <= va < img.end):
                continue
            got = list(md.disasm(img.data[va - img.base : va - img.base + 16], va, count=1))
            if got:
                end = va + got[0].size
                # Ghidra fuses 0x9B (WAIT) + FN* into FSTSW/FSTCW/FCLEX/FINIT/FSAVE/FSTENV;
                # Capstone splits them into a 1-byte WAIT followed by the FN* instruction.
                if got[0].mnemonic == "wait" and gmnem.upper() != "WAIT" and va + 1 < img.end:
                    got2 = list(md.disasm(img.data[va + 1 - img.base : va + 17 - img.base], va + 1, count=1))
                    if got2:
                        end = va + 1 + got2[0].size
            elif idx + 1 < len(addrs) and 0 < addrs[idx + 1][0] - va <= 15:
                end = addrs[idx + 1][0]
            else:
                end = va + 1
            if ranges and ranges[-1][1] == va:
                ranges[-1] = (ranges[-1][0], end)
            else:
                ranges.append((va, end))
        if not ranges:
            skipped += 1
            continue
        entries.append((entry, ranges))

    entries.sort()
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    out_path = MANIFEST_DIR / f"{name}.tsv"
    with out_path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(f"# sha256 {sha}\n")
        fh.write("entry\tranges\n")
        for entry, ranges in entries:
            span_s = ",".join(f"{a:08x}:{b:08x}" for a, b in ranges)
            fh.write(f"{entry:08x}\t{span_s}\n")
    print(f"  {name:16s} {len(entries):6d} functions -> {out_path.relative_to(ROOT)} ({out_path.stat().st_size // 1024} KB, skipped {skipped})")


def main():
    sys.path.insert(0, str(KIT / "tools"))
    sys.path.insert(0, str(KIT / "tools/recomp"))
    game_config = load_module("game_config", KIT / "tools/game_config.py")
    translate_mod = load_module("translate", KIT / "tools/recomp/translate.py")
    cfg = game_config.load(ROOT)
    print("Exporting address-only manifests:")
    for name, binary, listings, sha in module_list(cfg):
        export_one(name, binary, listings, sha, translate_mod)


if __name__ == "__main__":
    main()
