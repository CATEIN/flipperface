"""Find which source frame (and horizontal shift) a screenshot's scene region matches best.
Usage: python -I tools/match_shot.py <fw dir> <shot.png> <x0> <y0> <scale> <width>"""
import os
import sys

from PIL import Image

fw, shot, x0, y0, s, W = sys.argv[1], sys.argv[2], *map(int, sys.argv[3:])
im = Image.open(shot).convert('L')
scene = [[im.getpixel((x0 + x * s + s // 2, y0 + y * s + s // 2)) < 80 for x in range(W)] for y in range(64)]
best = []
for group in ('external', 'internal'):
    root = os.path.join(fw, 'assets', 'dolphin', group)
    for d in os.listdir(root):
        p = os.path.join(root, d)
        if not os.path.isdir(p):
            continue
        for f in os.listdir(p):
            if not f.endswith('.png'):
                continue
            fr = Image.open(os.path.join(p, f)).convert('L')
            w, h = fr.size
            px = fr.load()
            for crop in range(0, w - W + 1, 2):
                score = 0
                for y in range(16, 64):
                    fy = y - (64 - h)
                    for x in range(W):
                        v = fy >= 0 and px[crop + x, fy] < 128
                        score += v == scene[y][x]
                best.append((score, d, f, crop))
best.sort(reverse=True)
for b in best[:5]:
    print(b)
