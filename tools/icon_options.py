"""Explore 25x25 menu icons from Flipper's dolphin art: build/icon_sources.png shows each source at
full size next to its half-size downscale (several ways), all at 8x.
Usage: python -I tools/icon_options.py <fw dir>"""
import os
import sys

from PIL import Image, ImageDraw

fw = sys.argv[1]
SOURCES = ['Passport/passport_happy1_46x49.png', 'Passport/passport_happy2_46x49.png',
           'Passport/passport_okay1_46x49.png', 'Dolphin/WarningDolphin_45x42.png',
           'Dolphin/DolphinWait_59x54.png', 'Settings/dolph_cry_49x54.png']


def ink(path):
    im = Image.open(os.path.join(fw, 'assets', 'icons', path)).convert('L')
    return [[im.getpixel((x, y)) < 128 for x in range(im.width)] for y in range(im.height)], im.size


def half(px, w, h, rule):
    """2x2 blocks -> 1 pixel: ink when at least `rule` of the 4 are ink."""
    out = []
    for y in range(0, h - 1, 2):
        out.append([sum(px[y + dy][x + dx] for dy in (0, 1) for dx in (0, 1)) >= rule
                    for x in range(0, w - 1, 2)])
    return out


def show(rows, z):
    im = Image.new('RGB', (len(rows[0]) * z, len(rows) * z), (255, 85, 0))
    d = ImageDraw.Draw(im)
    for y, row in enumerate(rows):
        for x, v in enumerate(row):
            if v:
                d.rectangle((x * z, y * z, x * z + z - 1, y * z + z - 1), fill=(0, 0, 0))
    return im


z = 6
tiles = []
for s in SOURCES:
    px, (w, h) = ink(s)
    tiles.append((s.split('/')[-1], [show(px, z // 2)] + [show(half(px, w, h, r), z) for r in (1, 2)]))
sheet = Image.new('RGB', (1000, len(tiles) * 360), (40, 40, 40))
d = ImageDraw.Draw(sheet)
for i, (name, ims) in enumerate(tiles):
    y = i * 360 + 4
    d.text((6, y), name + '   (full, half: any ink, half: 2 of 4)', fill=(230, 230, 230))
    x = 6
    for im in ims:
        sheet.paste(im, (x, y + 16))
        x += im.width + 20
os.makedirs('build', exist_ok=True)
sheet.save(os.path.join('build', 'icon_sources.png'))
