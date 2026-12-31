#!/usr/bin/env python3
"""Contact sheet of the headless run's frames that show something: frame_sheet.py [count]"""
import glob, sys
from PIL import Image
n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
F = sorted(glob.glob('build/recomp/frames/*.ppm')); R = []
for f in F:
    i = Image.open(f).convert('RGB').resize((256, 192)); R.append((f[-8:-4], len(set(i.getdata())), i))
B = [r for r in R if r[1] > 8]; S = B[::max(1, len(B) // n)][:n] or R[:1]
W = Image.new('RGB', (1280, 192 * ((len(S) + 4) // 5)))
for k, (f, c, i) in enumerate(S): W.paste(i, (k % 5 * 256, k // 5 * 192))
W.save('logs/run/sheet.jpg'); print(len(F), 'frames,', len(B), 'with content; shown', [s[0] for s in S])
