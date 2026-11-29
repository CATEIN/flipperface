"""Watchface menu icon options (25x25, what the watch shows next to the face's name), all built from
the dolphin portrait on Flipper's Passport screen (passport_okay1_46x49), halved.
Writes store/menu_icons/icon_<style>_<color|bw>.png and build/menu_icons.png (a sheet: each icon
large, and at real size in a watch menu, normal and highlighted).
Usage: python -I tools/menu_icons.py <fw dir>"""
import os
import sys

from PIL import Image, ImageDraw

fw = sys.argv[1]
SIZE = 25
ORANGE = (255, 85, 0, 255)      # GColorOrange: the face's default screen
BLACK = (0, 0, 0, 255)
WHITE = (255, 255, 255, 255)
CLEAR = (0, 0, 0, 0)

src = Image.open(os.path.join(fw, 'assets', 'icons', 'Passport', 'passport_okay1_46x49.png')).convert('L')
W, H = src.size
ink = [[src.getpixel((x, y)) < 128 for x in range(W)] for y in range(H)]

# The dolphin: the white region holding (20, 20), flood-filled, then grown by its outline.
inside = [[False] * W for _ in range(H)]
stack = [(20, 20)]
while stack:
    x, y = stack.pop()
    if 0 <= x < W and 0 <= y < H and not ink[y][x] and not inside[y][x]:
        inside[y][x] = True
        stack += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
# holes inside it (the eye, the mouth line) count as dolphin too
body = [row[:] for row in inside]
for y in range(H):
    xs = [x for x in range(W) if inside[y][x]]
    if xs:
        for x in range(xs[0], xs[-1] + 1):
            body[y][x] = True
features = [[body[y][x] and ink[y][x] for x in range(W)] for y in range(H)]


def halve(grid, rule):
    return [[sum(grid[y + dy][x + dx] for dy in (0, 1) for dx in (0, 1) if y + dy < H and x + dx < W) >= rule
             for x in range(0, W, 2)] for y in range(0, H, 2)]


shape = halve(body, 2)            # 23 x 25
feat = halve(features, 1)
h, w = len(shape), len(shape[0])
outline = [[shape[y][x] and any(not (0 <= y + dy < h and 0 <= x + dx < w) or not shape[y + dy][x + dx]
                                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            for x in range(w)] for y in range(h)]
# the passport crops the dolphin at the bottom: no outline along that cut
for x in range(w):
    if shape[h - 1][x] and not (x > 0 and not shape[h - 1][x - 1]) and not (x < w - 1 and not shape[h - 1][x + 1]):
        outline[h - 1][x] = False
# Halving leaves the cheek and under-eye lines as stray dashes (row 13): drop them.
feat[13] = [False] * w
lines = [[outline[y][x] or feat[y][x] for x in range(w)] for y in range(h)]
OX, OY = (SIZE - w) // 2 + 1, SIZE - h  # sit on the bottom edge, nudged right


def canvas(bg=CLEAR):
    return Image.new('RGBA', (SIZE, SIZE), bg)


def plot(img, grid, color, ox=OX, oy=OY):
    for y, row in enumerate(grid):
        for x, v in enumerate(row):
            if v and 0 <= ox + x < SIZE and 0 <= oy + y < SIZE:
                img.putpixel((ox + x, oy + y), color)


def rounded_tile(color):
    img = canvas()
    ImageDraw.Draw(img).rounded_rectangle((0, 0, SIZE - 1, SIZE - 1), 4, fill=color)
    return img


def style_outline(color):
    img = canvas()
    plot(img, lines, BLACK)
    return img


def style_filled(color):
    img = canvas()
    plot(img, shape, ORANGE if color else WHITE)
    plot(img, lines, BLACK)
    return img


def style_tile(color):
    img = rounded_tile(ORANGE if color else WHITE)
    if not color:
        ImageDraw.Draw(img).rounded_rectangle((0, 0, SIZE - 1, SIZE - 1), 4, outline=BLACK)
    plot(img, lines, BLACK, oy=OY - 1)
    return img


def style_silhouette(color):
    img = canvas()
    plot(img, shape, BLACK)
    plot(img, feat, ORANGE if color else WHITE)
    return img


def style_screen(color):
    """A tiny Flipper screen: the status bar strip and the dolphin under it."""
    paper = ORANGE if color else WHITE
    img = rounded_tile(BLACK)
    d = ImageDraw.Draw(img)
    d.rectangle((2, 2, SIZE - 3, SIZE - 3), fill=paper)
    # status bar: a framed box at each end joined by a line, like Background_128x11
    d.rectangle((3, 3, 8, 6), outline=BLACK)
    d.rectangle((15, 3, 21, 6), outline=BLACK)
    d.line((9, 5, 14, 5), fill=BLACK)
    d.rectangle((17, 4, 19, 5), fill=BLACK)   # the battery's charge
    # the dolphin's head under the bar: its top 15 rows, peeking in from the bottom-right
    head = [row[4:] for row in lines[2:17]]
    plot(img, head, BLACK, ox=4, oy=8)
    d.rectangle((2, 2, SIZE - 3, SIZE - 3), outline=None)
    for y in range(SIZE):     # keep the dolphin inside the screen
        for x in range(SIZE):
            if (x < 2 or x > SIZE - 3 or y < 2 or y > SIZE - 3) and img.getpixel((x, y))[3]:
                img.putpixel((x, y), BLACK)
    ImageDraw.Draw(img).rounded_rectangle((0, 0, SIZE - 1, SIZE - 1), 4, outline=BLACK)
    corners = Image.new('L', (SIZE, SIZE), 0)
    ImageDraw.Draw(corners).rounded_rectangle((0, 0, SIZE - 1, SIZE - 1), 4, fill=255)
    img.putalpha(Image.composite(img.getchannel('A'), Image.new('L', (SIZE, SIZE), 0), corners))
    return img


STYLES = [('outline', style_outline), ('filled', style_filled), ('tile', style_tile),
          ('silhouette', style_silhouette), ('screen', style_screen)]

out_dir = os.path.join('store', 'menu_icons')
os.makedirs(out_dir, exist_ok=True)
made = []
for name, make in STYLES:
    for color in (True, False):
        img = make(color)
        img.save(os.path.join(out_dir, 'icon_%s_%s.png' % (name, 'color' if color else 'bw')))
    made.append((name, make(True), make(False)))


# ---- sheet: big, then at real size in a mock watch menu (normal row, highlighted row)
def on(bg, icon):
    base = Image.new('RGBA', icon.size, bg)
    base.alpha_composite(icon)
    return base.convert('RGB')


Z = 8
cell = SIZE * Z + 20
sheet = Image.new('RGB', (len(made) * cell + 20, 2 * SIZE * Z + 340), (40, 40, 40))
d = ImageDraw.Draw(sheet)
for i, (name, col, bw) in enumerate(made):
    x = 20 + i * cell
    d.text((x, 6), '%d  %s' % (i + 1, name), fill=(230, 230, 230))
    sheet.paste(on((255, 255, 255, 255), col).resize((SIZE * Z, SIZE * Z), Image.NEAREST), (x, 24))
    sheet.paste(on((255, 255, 255, 255), bw).resize((SIZE * Z, SIZE * Z), Image.NEAREST), (x, 34 + SIZE * Z))
    # real size, 2x for the sheet: a menu row on white and a highlighted (orange) row
    y = 50 + 2 * SIZE * Z
    for k, (bg, fg) in enumerate((((255, 255, 255), (0, 0, 0)), ((255, 85, 0), (255, 255, 255)),
                                   ((255, 255, 255), (0, 0, 0)), ((0, 0, 0), (255, 255, 255)))):
        icon = col if k < 2 else bw
        row = Image.new('RGB', (120, 31), bg)
        row.paste(on(bg + (255,), icon), (3, 3))
        ImageDraw.Draw(row).text((34, 9), 'Flipper Face', fill=fg)
        sheet.paste(row.resize((240, 62), Image.NEAREST), (x, y + k * 66))
d.text((20, 2 * SIZE * Z + 316), 'Top: colour (Time 2, Round 2) / black and white (2 Duo), 8x.  '
       'Below: at real size (2x) in a menu: colour row, colour highlighted, 2 Duo row, 2 Duo highlighted.',
       fill=(180, 180, 180))
os.makedirs('build', exist_ok=True)
sheet.save(os.path.join('build', 'menu_icons.png'))
print('menu icons written')
