"""Contact sheet of every shipped animation, to choose where each one is cropped on narrow screens.
Each row: a passive frame and an active frame at 2x, a ruler every 10 px, the Time 2 window (100 px,
red) and the Round 2 window (112 px, blue) as build_assets.py would place them.
Usage: python -I tools/crop_sheet.py <fw dir>  ->  build/crop_sheet.png"""
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_assets as B  # noqa: E402

fw = sys.argv[1]
Z = 2
rows = []
for i, rel in enumerate(B.ANIMS):
    path = os.path.join(fw, 'assets', 'dolphin', rel)
    meta, _ = B.parse_meta(open(os.path.join(path, 'meta.txt'), encoding='utf-8').read())
    order = [int(x) for x in meta['Frames order'].split()]
    passive = int(meta['Passive frames'])
    picks = [order[0], order[passive + (len(order) - passive) // 2] if len(order) > passive else order[-1]]
    focus = B.focus_x(rel, path)
    rows.append((i, rel, [Image.open(os.path.join(path, 'frame_%d.png' % f)).convert('RGB') for f in picks],
                 focus))

sheet = Image.new('RGB', (2 * (128 * Z + 10) + 10, len(rows) * (64 * Z + 30) + 10), (30, 30, 30))
d = ImageDraw.Draw(sheet)
y = 6
for i, rel, frames, focus in rows:
    d.text((10, y), '%d %s  focus %d' % (i, rel.split('/')[1], focus), fill=(230, 230, 230))
    y += 16
    for k, fr in enumerate(frames):
        x0 = 10 + k * (128 * Z + 10)
        canvas = Image.new('RGB', (128, 64), (255, 255, 255))
        canvas.paste(fr, (0, 64 - fr.height))
        sheet.paste(canvas.resize((128 * Z, 64 * Z), Image.NEAREST), (x0, y))
        for t in range(0, 129, 10):
            d.line((x0 + t * Z, y + 64 * Z, x0 + t * Z, y + 64 * Z + (6 if t % 50 == 0 else 3)),
                   fill=(200, 200, 200))
        for width, col, inset in ((100, (230, 40, 40), 0), (112, (60, 120, 255), 2)):
            c = max(0, min(128 - width, focus - width // 2))
            d.rectangle((x0 + c * Z - inset, y - inset, x0 + (c + width) * Z - 1 + inset,
                         y + 64 * Z - 1 + inset), outline=col)
    y += 64 * Z + 14
os.makedirs('build', exist_ok=True)
sheet.save(os.path.join('build', 'crop_sheet.png'))
