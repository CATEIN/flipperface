"""App store artwork from Flipper's own pixels: store/icon_large.png (144x144), store/icon_small.png
(48x48) and an early banner (store/banners/banner_0_original.png), all in the face's look (black pixels on orange).
Usage: python -I tools/store_art.py <fw dir>"""
import os
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_assets as B  # noqa: E402

fw = sys.argv[1]
ORANGE = (255, 85, 0)      # GColorOrange, the face's default screen colour
BLACK = (0, 0, 0)
DOLPHIN = os.path.join(fw, 'assets', 'dolphin', 'external')


def ink_of(anim, frame):
    im = Image.open(os.path.join(DOLPHIN, anim, 'frame_%d.png' % frame)).convert('L')
    return im


def pixel_art(src, box, scale, size, at):
    """Paste src's `box` (black pixels) scaled `scale`x onto an orange canvas of `size` at `at`."""
    out = Image.new('RGB', size, ORANGE)
    region = src.crop(box)
    for y in range(region.height):
        for x in range(region.width):
            if region.getpixel((x, y)) < 128:
                for dy in range(scale):
                    for dx in range(scale):
                        px, py = at[0] + x * scale + dx, at[1] + y * scale + dy
                        if 0 <= px < size[0] and 0 <= py < size[1]:
                            out.putpixel((px, py), BLACK)
    return out


def text(img, font, s, x, baseline, scale, color):
    for ch in s:
        g = font['glyphs'].get(ord(ch))
        if not g:
            continue
        w, h, xo, yo, dx, px = g
        top = baseline - (h + yo) * scale
        for yy in range(h):
            for xx in range(w):
                if px[yy * w + xx]:
                    for sy in range(scale):
                        for sx in range(scale):
                            img.putpixel((x + (xo + xx) * scale + sx, top + yy * scale + sy), color)
        x += dx * scale


def text_width(font, s, scale):
    return sum(font['glyphs'][ord(c)][4] for c in s if ord(c) in font['glyphs']) * scale


os.makedirs('store', exist_ok=True)
# Icons: the big dolphin head from Furippa (frame 0 is just the face).
face = ink_of('L1_Furippa1_128x64', 0)
pixel_art(face, (0, 0, 72, 64), 2, (144, 144), (0, 8)).save(os.path.join('store', 'icon_large.png'))
small = Image.new('RGB', (48, 48), ORANGE)
head = face.crop((0, 4, 72, 64)).resize((48, 40), Image.BOX)
for y in range(head.height):
    for x in range(head.width):
        if head.getpixel((x, y)) < 150:
            small.putpixel((x, 4 + y), BLACK)
small.save(os.path.join('store', 'icon_small.png'))

# Banner: the Waves scene at 2x on the right, the name in Flipper's fonts on the left.
src = open(os.path.join(fw, 'lib', 'u8g2', 'u8g2_fonts.c'), encoding='latin-1').read()
primary = B.load_u8g2_font(src, 'u8g2_font_helvB08_tr')
secondary = B.load_u8g2_font(src, 'u8g2_font_haxrcorp4089_tr')
waves = ink_of('L1_Waves_128x50', 0)
banner = pixel_art(waves, (0, 0, 128, 50), 3, (720, 320), (720 - 128 * 3 - 8, 320 - 50 * 3 - 20))
text(banner, primary, 'Flipper Face', 36, 110, 5, BLACK)
text(banner, secondary, 'The Flipper Zero desktop', 40, 170, 3, BLACK)
text(banner, secondary, 'for your Pebble', 40, 205, 3, BLACK)
banner.save(os.path.join('store', 'banners', 'banner_0_original.png'))  # the store banner is tools/banners.py's banner_3
print('store art written')
