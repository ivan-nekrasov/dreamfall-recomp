#!/usr/bin/env python3
"""Count media signatures in the paks (parallel, plain byte search)."""
import glob, struct, collections, mmap
from concurrent.futures import ProcessPoolExecutor
K = {'png': b'\x89PNG\r\n\x1a\n', 'jpg': b'\xff\xd8\xff\xe0\x00\x10JFIF', 'dds': b'DDS \x7c\0\0\0', 'BIKi': b'BIKi', 'BIKh': b'BIKh', 'BIKg': b'BIKg', 'BIKf': b'BIKf', 'riff': b'WAVEfmt ', 'ogg': b'OggS\0\x02', 'id3': b'ID3\x03\0', 'tga2': b'TRUEVISION-XFILE'}
def one(f):
    C, F = collections.Counter(), collections.Counter()
    with open(f, 'rb') as h, mmap.mmap(h.fileno(), 0, access=mmap.ACCESS_READ) as m:
        for k, p in K.items():
            i = m.find(p)
            while i >= 0:
                C[k] += 1
                if k == 'dds' and i + 128 <= len(m):
                    b = m[i:i+128]; mip, = struct.unpack_from('<I', b, 28); pf, cc, bits, r, g, bl, a = struct.unpack_from('<I4s5I', b, 80); c2, = struct.unpack_from('<I', b, 112)
                    F[(cc.decode('latin1').strip('\0') if pf & 4 else f'{bits}b {r:x}/{g:x}/{bl:x}/{a:x} f{pf:x}', 'cube' if c2 & 0x200 else 'vol' if c2 & 0x200000 else '2d', 'mips' if mip > 1 else '1')] += 1
                if k == 'riff': F['wavfmt %d ch%d %d' % struct.unpack_from('<HHI', m, i + 12)] += 1
                i = m.find(p, i + 4)
    return C, F
if __name__ == '__main__':
    C, F = collections.Counter(), collections.Counter()
    with ProcessPoolExecutor(8) as ex:
        for c, f in ex.map(one, sorted(glob.glob('original/bin/res/*.pak'), key=lambda p: 'vox' in p)): C += c; F += f
    print(dict(C)); print(F.most_common(30))
