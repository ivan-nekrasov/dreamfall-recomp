#!/usr/bin/env python3
"""Compile every generated chunk for arm64 (no link): does the translation build at all?"""
import glob, os, subprocess, time
from concurrent.futures import ThreadPoolExecutor
os.makedirs('build/objtest', exist_ok=True); t = time.time()
def cc(f):
    r = subprocess.run(['clang','-c','-O1','-std=c11','-w','-fno-strict-aliasing','-ffp-contract=off','-Ikit/runtime','-Ikit','-Ibuild/recomp/gen',f,'-o','build/objtest/'+os.path.basename(f)[:-2]+'.o'], capture_output=True, text=True)
    return f, r.returncode, r.stderr
R = list(ThreadPoolExecutor(8).map(cc, sorted(glob.glob('build/recomp/gen/*.c'))))
bad = [r for r in R if r[1]]
print('compiled', len(R)-len(bad), 'of', len(R), 'in %.0f s' % (time.time()-t))
for f, _, e in bad[:5]: print(f, e[:600])
