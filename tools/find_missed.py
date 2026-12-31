#!/usr/bin/env python3
"""Code addresses that relocations name and the translation does not carry, per module.
Relocated operands name every table and pointer the linker knew, so nothing a table reaches is missed."""
import re, struct, sys, tomllib, glob, pefile, capstone
cfg = tomllib.load(open('game.toml', 'rb')); G = 'build/recomp/gen'
mods = [('exe', 'original/dreamfall.exe', [f'{G}/table.c'])] + [(k, m['path'], glob.glob(f'{G}/aux-{k}/table.c')) for k, m in cfg['modules']['aux'].items()]
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
for key, path, tables in mods:
    pe = pefile.PE(path); base = pe.OPTIONAL_HEADER.ImageBase; img = pe.get_memory_mapped_image()
    known = set(int(x, 16) for t in tables for x in re.findall(r'0x([0-9a-f]{6,8})', open(t).read()))
    code = [(base + s.VirtualAddress, base + s.VirtualAddress + s.Misc_VirtualSize) for s in pe.sections if s.Characteristics & 0x20000000]
    inside = lambda a: any(l <= a < h for l, h in code); refs = {}
    for b in pe.DIRECTORY_ENTRY_BASERELOC:
        for e in b.entries:
            if e.type == 3:
                v, = struct.unpack_from('<I', img, e.rva)
                if inside(v) and v not in known: refs.setdefault(v, []).append(base + e.rva)
    relocated = {base + e.rva for b in pe.DIRECTORY_ENTRY_BASERELOC for e in b.entries if e.type == 3}
    def table(a):  # a jump table is relocated words; its index bytes are small numbers
        return a in relocated or max(img[a - base:a - base + 8]) < 32
    refs = {a: r for a, r in refs.items() if not table(a)}
    odd = {'aam', 'aad', 'aaa', 'aas', 'daa', 'das', 'in', 'out', 'insb', 'insd', 'outsb', 'outsd', 'retf', 'salc', 'iretd', 'into', 'int', 'int1', 'arpl', 'bound',
           'les', 'lds', 'hlt', 'cli', 'sti', 'clc', 'stc', 'cmc', 'std', 'loop', 'loope', 'loopne', 'jecxz', 'ljmp', 'lcall', 'enter', 'xlatb', 'popfd', 'sldt', 'icebp', 'wait'}
    def sound(start):  # follow every branch: plausible instructions only, and a real way out
        seen, todo, out = set(), [start], False
        while todo:
            a = todo.pop()
            while a not in seen:
                i = next(md.disasm(img[a - base:a - base + 16], a), None) if inside(a) else None
                if i is None or i.mnemonic in odd or len(seen) > 6000 or i.bytes[:2] in (b'\x00\x00', b'\xff\xff'): return False
                if i.mnemonic == 'int3': return False
                seen.add(a)
                if i.mnemonic[0] == 'j' and i.op_str.startswith('0x'): todo.append(int(i.op_str, 16))
                if i.mnemonic in ('ret', 'jmp'): out = True; break
                a += i.size
        return out and len(seen) > 2
    def handler(a):  # an SEH landing belongs to the function around it
        return img[a - base:a - base + 3] == b'\x8b\x65\xe8'
    def boundary(a):  # what precedes a function: padding, a return or a jump
        b = img[a - base - 5:a - base]
        return b[-1] in (0xcc, 0x90, 0xc3) or b[2] == 0xc2 or b[0] == 0xe9 or b[3] == 0xeb or b[-3:] in (b'\x8d\x49\x00', b'\x8d\x64\x24') or b[-2:] == b'\x8b\xff' or a in (l for l, _ in code)
    good = sorted(a for a in refs if not handler(a) and boundary(a) and sound(a))
    rest = sorted(a for a in refs if a not in good and not handler(a) and sound(a))
    print(f'== {key}: {len(known)} known, {len(refs)} unknown, {len(good)} functions, {len(rest)} plausible without a boundary')
    print('  functions = [' + ', '.join('0x%08x' % a for a in good) + ']')
    for a in rest[:12]: print(f'  ? {a:08x}:', ' | '.join(f'{i.mnemonic} {i.op_str}' for i in list(md.disasm(img[a - base:a - base + 40], a))[:4])[:120])
