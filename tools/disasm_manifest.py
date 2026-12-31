#!/usr/bin/env python3
"""Generate translation listings from manifest/*.tsv using Capstone (no Ghidra).

    .venv/bin/python tools/disasm_manifest.py [--out analysis/decompiled]

Reads the address-only function manifests committed in manifest/ together with
the user's own verified PE files (original/dreamfall.exe and the rebased DLLs
from tools/rebase_pe.py), disassembles each interval with Capstone, and emits
the exact listing layout expected by kit/tools/recomp/translate.py.
"""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "kit"
MANIFEST_DIR = ROOT / "manifest"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def module_list(cfg, out_root):
    exe_name = cfg["game"]["executable"]
    exe_out = out_root / exe_name if out_root else cfg["listings_path"]
    out = [(exe_name, cfg["developer_exe_path"], exe_out, cfg["game"]["sha256"])]
    for m in cfg.get("aux_modules", []):
        m_out = out_root / m["name"] if out_root else m["listings_path"]
        out.append((m["name"], m["path"], m_out, m["sha256"]))
    return out


def disasm_one(name, binary_path, listings_path, expected_sha, translate_mod):
    manifest_path = MANIFEST_DIR / f"{name}.tsv"
    if not manifest_path.is_file():
        sys.exit(f"Missing manifest: {manifest_path}")
    if not binary_path.is_file():
        sys.exit(f"Missing game binary: {binary_path}")
    sha = hashlib.sha256(binary_path.read_bytes()).hexdigest()
    if sha != expected_sha:
        sys.exit(
            f"Unsupported {name}:\n"
            f"  found SHA-256:    {sha}\n"
            f"  expected SHA-256: {expected_sha}\n"
            f"Dreamfall GOG 1.0 (18470) is required."
        )

    lines = manifest_path.read_text(encoding="utf-8").splitlines()
    if not lines or not lines[0].startswith("# sha256 "):
        sys.exit(f"Malformed manifest header in {manifest_path}")
    m_sha = lines[0].split()[2]
    if m_sha != expected_sha:
        sys.exit(f"Manifest {manifest_path} SHA-256 {m_sha} != game.toml {expected_sha}")

    img = translate_mod.Image(str(binary_path))
    md = img.md
    if md is None:
        sys.exit("Capstone is required (pip install -r kit/requirements-dev.txt)")
    md.detail = True

    fn_dir = listings_path / "functions"
    fn_dir.mkdir(parents=True, exist_ok=True)

    tsv_rows = ["address\tname\tbytes\tstatus\tmessage"]
    total_insns = 0
    skipped_bytes = 0
    raw_insns = 0
    t0 = time.time()

    for line in lines[2:]:
        if not line:
            continue
        entry_s, spans_s = line.split("\t")
        entry = int(entry_s, 16)
        nbytes = 0
        asm_lines = []
        for span in spans_s.split(","):
            lo_s, hi_s = span.split(":")
            lo, hi = int(lo_s, 16), int(hi_s, 16)
            nbytes += hi - lo
            va = lo
            while va < hi:
                chunk = img.data[va - img.base : min(hi, va + 16) - img.base]
                got = list(md.disasm(chunk, va, count=1))
                if not got:
                    skipped_bytes += 1
                    va += 1
                    continue
                ci = got[0]
                try:
                    insn = img.to_insn(ci)
                    asm_lines.append(insn.raw)
                    total_insns += 1
                except translate_mod.TranslateError:
                    # Preserve an explicit unmodelled line so translate.py emits a trap
                    # at the exact address rather than silently dropping the opcode.
                    asm_lines.append(f"{ci.address:08x}  {ci.mnemonic.upper()} {ci.op_str}".rstrip())
                    raw_insns += 1
                va += ci.size
        if not asm_lines:
            continue
        (fn_dir / f"{entry:08x}.asm").write_text("\n".join(asm_lines) + "\n", encoding="utf-8")
        tsv_rows.append(f"{entry:08x}\tFUN_{entry:08x}\t{nbytes}\tmanifest\t")

    (listings_path / "functions.tsv").write_text("\n".join(tsv_rows) + "\n", encoding="utf-8")
    (listings_path / "inputs.json").write_text(
        json.dumps(
            {
                "executable_sha256": sha,
                "annotations_revision": None,
                "source": "manifest + capstone",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    dt = time.time() - t0
    extra = []
    if raw_insns:
        extra.append(f"{raw_insns} raw fallback")
    if skipped_bytes:
        extra.append(f"{skipped_bytes} undecodable bytes")
    print(
        f"  {name:16s} {len(tsv_rows) - 1:6d} functions, {total_insns:7d} insns in {dt:.2f}s"
        + (f" ({', '.join(extra)})" if extra else ""),
        flush=True,
    )
    if skipped_bytes:
        sys.exit(f"{name}: {skipped_bytes} undecodable byte(s) inside manifest spans; refusing to continue.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=None, help="override output dir (default: game.toml listings_path)")
    ap.add_argument("--only", nargs="*", type=str.lower, help="disassemble only these modules")
    args = ap.parse_args()

    sys.path.insert(0, str(KIT / "tools"))
    sys.path.insert(0, str(KIT / "tools/recomp"))
    game_config = load_module("game_config", KIT / "tools/game_config.py")
    translate_mod = load_module("translate", KIT / "tools/recomp/translate.py")
    cfg = game_config.load(ROOT)
    only = set(args.only or [])
    t0 = time.time()
    print("Disassembling modules from manifest (Capstone, no Ghidra):")
    for name, binary, listings, sha in module_list(cfg, args.out):
        if only and name.lower() not in only:
            continue
        disasm_one(name, binary, listings, sha, translate_mod)
    print(f"Done in {time.time() - t0:.2f}s.")


if __name__ == "__main__":
    main()
