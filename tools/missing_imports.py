#!/usr/bin/env python3
"""Imports of the game and its libraries that the runtime neither implements nor binds to a translated DLL."""
import re, glob, pefile, collections, tomllib
cfg = tomllib.load(open('game.toml', 'rb')); aux = {m['name'].lower(): m['path'] for m in cfg['modules']['aux'].values()}
impl, stub = set(), set()
for f in glob.glob('kit/runtime/*.cpp') + glob.glob('kit/dx/*.cpp'):
    s = open(f, errors='ignore').read()
    for dll, name, args, fn in re.findall(r'\{\s*"([\w.]+)"\s*,\s*"([^"]+)"\s*,\s*(-?\w+|[^,{}]+?)\s*,\s*([\w:]+)\s*[,}]', s):
        (stub if fn in ('nullptr', 'NULL') else impl).add((re.sub(r'\d+(?=\.)', '', dll.lower()) if dll.lower().startswith('d3dx9') else dll.lower(), name))
    for dll, pat in (('mss32.dll', r'AIL\((\w+),\s*(\d+),\s*(\w+)\)'), ('binkw32.dll', r'BINK\((\w+),\s*(\d+),\s*(\w+)\)')):
        for n, b, fn in re.findall(pat, s): impl.add((dll, ('_AIL_' if 'mss' in dll else '_Bink') + n + '@' + b))
need = collections.defaultdict(list)
for p in ['original/dreamfall.exe'] + list(aux.values()):
    pe = pefile.PE(p, fast_load=True); pe.parse_data_directories()
    for e in getattr(pe, 'DIRECTORY_ENTRY_IMPORT', []):
        d = e.dll.decode().lower()
        if d in aux: continue
        k = re.sub(r'\d+(?=\.)', '', d) if d.startswith('d3dx9') else d
        for i in e.imports:
            n = i.name.decode() if i.name else '#%d' % i.ordinal
            if (k, n) not in impl: need[(d, n, 'stub' if (k, n) in stub else 'none')].append(p.split('/')[-1])
for (d, n, w), who in sorted(need.items()): print(f'{w:5} {d:14} {n:36} {" ".join(sorted(set(who)))}')
print(len(need), 'missing;', len(impl), 'implemented,', len(stub), 'declared only')
