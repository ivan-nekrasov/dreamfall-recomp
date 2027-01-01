"""Relocate a game's runtime DLLs to the bases game.toml names.

The kit maps every module at its preferred base and has no relocation
support. DLLs whose own bases collide or lie outside the guest arena are
rewritten by their .reloc tables; the player's files are never touched.

    python rebase.py --game-dir <game> <folder with the DLLs>

prints each module's new size and SHA-256, for writing game.toml."""

import argparse
import hashlib
from pathlib import Path
import struct
import sys


def rebase(data, new_base):
    data = bytearray(data)
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    nsec = struct.unpack_from("<H", data, pe + 6)[0]
    opt_size = struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    if struct.unpack_from("<H", data, opt)[0] != 0x10B:
        raise ValueError("not a PE32 image")
    old_base, = struct.unpack_from("<I", data, opt + 28)
    size_image, = struct.unpack_from("<I", data, opt + 56)
    ndirs, = struct.unpack_from("<I", data, opt + 92)
    secs = []
    for i in range(nsec):
        o = opt + opt_size + i * 40
        vsize, va, rsize, raw = struct.unpack_from("<IIII", data, o + 8)
        secs.append((va, max(vsize, rsize), raw, rsize))

    def off(rva):
        for va, span, raw, rsize in secs:
            if va <= rva < va + span:
                if rva - va >= rsize:
                    raise ValueError("relocation target %#x is in uninitialised data" % rva)
                return raw + rva - va
        raise ValueError("rva %#x is outside every section" % rva)

    if ndirs <= 5:
        raise ValueError("no relocation directory")
    rel_rva, rel_size = struct.unpack_from("<II", data, opt + 96 + 5 * 8)
    if not rel_rva or not rel_size:
        raise ValueError("image has no relocations (stripped)")
    delta = (new_base - old_base) & 0xFFFFFFFF
    p, end, count = off(rel_rva), off(rel_rva) + rel_size, 0
    while p + 8 <= end:
        page, block = struct.unpack_from("<II", data, p)
        if block < 8:
            break
        for k in range((block - 8) // 2):
            entry, = struct.unpack_from("<H", data, p + 8 + 2 * k)
            kind, at = entry >> 12, entry & 0xFFF
            if kind == 0:          # IMAGE_REL_BASED_ABSOLUTE: padding
                continue
            if kind != 3:          # only HIGHLOW occurs in x86 images
                raise ValueError("unsupported relocation type %d" % kind)
            o = off(page + at)
            v, = struct.unpack_from("<I", data, o)
            struct.pack_into("<I", data, o, (v + delta) & 0xFFFFFFFF)
            count += 1
        p += block
    struct.pack_into("<I", data, opt + 28, new_base)   # ImageBase
    struct.pack_into("<I", data, opt + 64, 0)          # CheckSum (no longer valid)
    if ndirs > 11:                                     # bound imports point at the old bases
        struct.pack_into("<II", data, opt + 96 + 11 * 8, 0, 0)
    return bytes(data), old_base, size_image, count


def find(folder, name):
    """A file by name, without case: installers disagree about it."""
    return next((p for p in Path(folder).iterdir() if p.name.lower() == name.lower()), None)


def rebase_modules(cfg, source, out=None):
    """Check the rebased DLLs against game.toml and optionally write them to `out`."""
    ready = []
    for module in cfg["aux_modules"]:
        src = find(source, module["name"])
        if src is None:
            raise FileNotFoundError(module["name"])
        try:
            data = rebase(src.read_bytes(), module["base"])[0]
        except struct.error as error:
            raise ValueError("%s is not a valid PE32 image" % module["name"]) from error
        if hashlib.sha256(data).hexdigest() != module["sha256"]:
            raise ValueError("%s is not the supported version" % module["name"])
        ready.append((module["name"], data))
    if out is None:
        return
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for name, data in ready:
        (out / name).write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game-dir", type=Path, required=True)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import game_config
    for module in game_config.load(args.game_dir)["aux_modules"]:
        data, old, size, count = rebase(find(args.source, module["name"]).read_bytes(), module["base"])
        print("%-14s %#010x -> %#010x  size %#x  %d relocations  sha256 %s"
              % (module["name"], old, module["base"], size, count, hashlib.sha256(data).hexdigest()))


if __name__ == "__main__":
    main()
