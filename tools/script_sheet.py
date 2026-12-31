#!/usr/bin/env python3
"""The dumps of the last scripted run side by side, in script order: logs/run/script_sheet.jpg"""
import re, sys
from PIL import Image, ImageDraw
names = [l.split()[1] for l in open(sys.argv[1]) if l.startswith('dump ')]; n = len(names); W = Image.new('RGB', (1500, 395 * ((n + 2) // 3)))
for k, m in enumerate(names):
    try: i = Image.open(f'{sys.argv[2] if len(sys.argv) > 2 else "build/script-frames"}/smoke_{m}_present.ppm').convert('RGB')
    except FileNotFoundError: print('missing', m); continue
    s = i.size; i.thumbnail((495, 372)); W.paste(i, (k % 3 * 500, k // 3 * 395 + 18)); ImageDraw.Draw(W).text((k % 3 * 500 + 4, k // 3 * 395 + 3), f'{m} {s[0]}x{s[1]}', fill='yellow')
W.save('logs/run/script_sheet.jpg', quality=88)
