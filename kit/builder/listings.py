"""Write the listings the translator reads, from address-only manifests.

A manifest (manifest/<module>.tsv) holds the address ranges of a module's
functions and the SHA-256 of the file they were found in, nothing of the file
itself. The player's own copy is decoded here, with Capstone, into the layout
tools/recomp/translate.py expects of a disassembler's export."""

from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/recomp"))

ROWS_PER_TASK = 1000


def read_manifest(path, sha256):
    """[(entry, [(start, end), ...]), ...]"""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    if lines[0].split() != ["#", "sha256", sha256]:
        raise ValueError("%s was made for another file than game.toml names" % path)
    rows = []
    for line in filter(None, lines[2:]):
        entry, spans = line.split("\t")
        rows.append((int(entry, 16), [tuple(int(v, 16) for v in span.split(":")) for span in spans.split(",")]))
    return rows


def decode(binary, folder, rows):
    """Write one .asm file per function; return the rows of functions.tsv."""
    import translate
    image = translate.Image(str(binary))
    image.md.detail = True
    index = []
    for entry, spans in rows:
        lines = []
        for va, end in spans:
            while va < end:
                code = image.data[va - image.base:min(end, va + 16) - image.base]
                insn = next(image.md.disasm(code, va, count=1), None)
                if insn is None:
                    raise ValueError("%s: no instruction at %08x, inside a function" % (Path(binary).name, va))
                try:
                    lines.append(image.to_insn(insn).raw)
                except translate.TranslateError:
                    # Kept as it is, so that the translator puts a trap at this very address.
                    lines.append(("%08x  %s %s" % (insn.address, insn.mnemonic.upper(), insn.op_str)).rstrip())
                va += insn.size
        if lines:
            (Path(folder) / ("%08x.asm" % entry)).write_text("\n".join(lines) + "\n", encoding="utf-8")
            index.append("%08x\tFUN_%08x\t%d\tmanifest\t" % (entry, entry, sum(hi - lo for lo, hi in spans)))
    return index


def write_listings(modules, manifests, jobs):
    """`modules`: (name, binary, listings folder, sha256). Raises ValueError when a file is not the one expected."""
    tasks = []
    pool = ProcessPoolExecutor(jobs)
    try:
        for name, binary, out, sha256 in modules:
            if hashlib.sha256(Path(binary).read_bytes()).hexdigest() != sha256:
                raise ValueError("%s is not the supported version" % name)
            rows = read_manifest(Path(manifests) / (name + ".tsv"), sha256)
            folder = Path(out) / "functions"
            folder.mkdir(parents=True, exist_ok=True)
            tasks.append((out, sha256, [pool.submit(decode, str(binary), str(folder), rows[i:i + ROWS_PER_TASK])
                                        for i in range(0, len(rows), ROWS_PER_TASK)]))
        for out, sha256, parts in tasks:
            index = ["address\tname\tbytes\tstatus\tmessage"] + [row for part in parts for row in part.result()]
            (Path(out) / "functions.tsv").write_text("\n".join(index) + "\n", encoding="utf-8")
            (Path(out) / "inputs.json").write_text(json.dumps(
                {"executable_sha256": sha256, "annotations_revision": None, "source": "manifest + capstone"},
                indent=2) + "\n", encoding="utf-8")
    finally:
        pool.shutdown(cancel_futures=True)
