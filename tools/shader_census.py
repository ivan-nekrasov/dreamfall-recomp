#!/usr/bin/env python3
"""List the shader programs stored as text in the game's paks (local study aid; output stays in build/)."""
import re, glob, os, collections, hashlib, json
P = {}; ops = collections.Counter(); direc = collections.Counter(); ver = collections.Counter(); inc = collections.Counter(); names = set()
start = re.compile(rb'(?:[\t\n\r\x20-\x7e])+')
for f in sorted(glob.glob('original/bin/res/*.pak')):
    b = open(f, 'rb').read()
    for m in re.finditer(rb'(?m)^[ \t]*([vp]s)[._]([123])[._]([0-9x]+)', b):
        i = m.start()
        while i and (b[i-1] in (9, 10, 13) or 32 <= b[i-1] < 127): i -= 1
        j = m.end()
        while j < len(b) and (b[j] in (9, 10, 13) or 32 <= b[j] < 127): j += 1
        t = b[i:j].decode('latin1'); h = hashlib.sha1(t.encode()).hexdigest()[:10]
        if h not in P: P[h] = (os.path.basename(f), i, t)
    for m in re.finditer(rb'art/shaders/[\w/.]+', b): names.add(m.group(0).decode())
os.makedirs('build/shaders', exist_ok=True)
for h, (f, i, t) in P.items():
    open(f'build/shaders/{h}.txt', 'w').write(t)
    for l in t.splitlines():
        l = re.split(r';|//', l)[0].strip()
        if not l: continue
        if l[0] == '#': direc[l.split()[0]] += 1; inc[l] += l.startswith('#include'); continue
        m = re.match(r'([vp]s)[._]([123])[._](\w+)', l)
        if m: ver[m.group(0)] += 1; continue
        ops[re.split(r'[\s]', l.lstrip('+ '))[0].lower()] += 1
print('programs', len(P), 'versions', dict(ver)); print('directives', dict(direc)); print('includes', {k: v for k, v in inc.items() if v})
print('ops', ops.most_common(120)); print('names', len(names)); print('\n'.join(sorted(names)[:60]))
