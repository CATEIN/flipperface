"""Banner options for the app store page (720x320): store/banners/banner_N.png + build/banners.png.
Everything is drawn from Flipper's own pixels, fonts and status bar (via build_assets.py).
Usage: python -I tools/banners.py <fw dir>"""
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_assets as B  # noqa: E402

fw = sys.argv[1]
W, H = 720, 320
ORANGE = (255, 85, 0)       # GColorOrange: the face's default
FLIPPER = (255, 130, 0)     # Flipper Zero's own LCD orange
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
DOLPHIN = os.path.join(fw, 'assets', 'dolphin', 'external')
SRC = open(os.path.join(fw, 'lib', 'u8g2', 'u8g2_fonts.c'), encoding='latin-1').read()
PRIMARY = B.load_u8g2_font(SRC, 'u8g2_font_helvB08_tr')
SECONDARY = B.load_u8g2_font(SRC, 'u8g2_font_haxrcorp4089_tr')
BIG = B.load_u8g2_font(SRC, 'u8g2_font_profont22_tn')


class Canvas:
    """Flipper-pixel drawing onto an RGB image: pixel (x, y) is a scale x scale block at origin."""

    def __init__(self, img, ox, oy, scale, ink=BLACK, paper=ORANGE):
        self.img, self.ox, self.oy, self.s, self.ink, self.paper = img, ox, oy, scale, ink, paper
        self.d = ImageDraw.Draw(img)

    def dot(self, x, y, color):
        c = self.ink if color else self.paper
        x0, y0 = self.ox + x * self.s, self.oy + y * self.s
        self.d.rectangle((x0, y0, x0 + self.s - 1, y0 + self.s - 1), fill=c)

    def box(self, x, y, w, h, color):
        if w <= 0 or h <= 0:
            return
        c = self.ink if color else self.paper
        self.d.rectangle((self.ox + x * self.s, self.oy + y * self.s,
                          self.ox + (x + w) * self.s - 1, self.oy + (y + h) * self.s - 1), fill=c)

    def line(self, x0, y0, x1, y1, color):
        dx, sx = abs(x1 - x0), 1 if x0 < x1 else -1
        dy, sy = -abs(y1 - y0), 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.dot(x0, y0, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def rframe(self, x, y, w, h):
        self.box(x + 1, y, w - 2, 1, 1)
        self.box(x + 1, y + h - 1, w - 2, 1, 1)
        self.box(x, y + 1, 1, h - 2, 1)
        self.box(x + w - 1, y + 1, 1, h - 2, 1)

    def bits(self, x, y, w, h, data, mode='solid', sx=0, stride=None):
        stride = stride or (w + 7) // 8
        for r in range(h):
            for c in range(w):
                bx = sx + c
                on = data[r * stride + bx // 8] >> (bx % 8) & 1
                if mode == 'solid':
                    self.dot(x + c, y + r, on)
                elif on:
                    self.dot(x + c, y + r, 1 if mode == 'ink' else 0)

    def icon(self, x, y, rel, mode='solid'):
        w, h, data = B.load_bits(os.path.join(fw, 'assets', 'icons', rel))
        self.bits(x, y, w, h, data, mode)

    def text(self, font, x, baseline, s, color=1):
        for ch in s:
            g = font['glyphs'].get(ord(ch))
            if not g:
                continue
            w, h, xo, yo, dx, px = g
            top = baseline - (h + yo)
            for yy in range(h):
                for xx in range(w):
                    if px[yy * w + xx]:
                        self.dot(x + xo + xx, top + yy, color)
            x += dx


def str_width(font, s):
    gs = [font['glyphs'][ord(c)] for c in s if ord(c) in font['glyphs']]
    if not gs:
        return 0
    return sum(g[4] for g in gs) - gs[-1][4] + gs[-1][0] + gs[-1][2]


def frame_bits(anim, n):
    w, h, data = B.load_bits(os.path.join(DOLPHIN, anim, 'frame_%d.png' % n))
    return w, h, data


def scene(cv, anim, n, crop=0, width=128):
    """A desktop animation frame at the bottom of a 64-tall scene, like the Flipper draws it."""
    w, h, data = frame_bits(anim, n)
    cv.box(0, 0, width, 64, 0)
    cv.bits(0, 64 - h, width, h, data, 'solid', sx=crop, stride=(w + 7) // 8)


def bubble(cv, x, y, text, ah='right', av='bottom'):
    """elements_bubble_str() with FontSecondary (right/bottom and left/center arrows only)."""
    f = SECONDARY
    fh = f['max_h'] + 1
    lines = text.split('\n')
    fw_ = max(str_width(f, l) for l in lines) + 8
    fhh = fh * len(lines) + 4
    cv.box(x + 1, y + 1, fw_ - 2, fhh - 2, 0)
    cv.rframe(x, y, fw_, fhh)
    ty = y - 1 + fh
    for l in lines:
        cv.text(f, x + 4, ty, l)
        ty += fh
    if ah == 'right':
        x1, y1, x2, y2, x3, y3 = x + fw_ - 1, y + fhh - 5, x + fw_ + 3, y + fhh - 1, x + fw_ - 1, y + fhh - 1
        cv.box(x2 - 3, y2 - 2, 2, 2, 0)
    else:
        my = y + (fhh - 1) // 2
        x1, y1, x2, y2, x3, y3 = x, my - 4, x - 4, my, x, my + 4
        cv.box(x2 + 2, y2 - 2, 2, 5, 0)
        cv.dot(x2 + 1, y2, 0)
    cv.line(x3, y3, x1, y1, 0)
    cv.line(x1, y1, x2, y2, 1)
    cv.line(x2, y2, x3, y3, 1)


def status_bar(cv, width, clock='10:08', battery=80):
    """gui_redraw_status_bar() with SD + Bluetooth on the left and clock + battery on the right."""
    ink, fill = B.status_bar(fw, width)
    cv.bits(0, 0, width, 11, fill, 'paper')
    cv.bits(0, 0, width, 11, ink, 'ink')
    x, right = width - 1, 0
    right += 28
    x -= 28
    cv.box(x - 1, 1, 28, 10, 0)
    cv.icon(x, 2, 'StatusBar/Battery_26x8.png')
    cv.box(x + 2, 4, (battery + 4) // 5, 4, 1)
    w = str_width(PRIMARY, clock) - 1
    right += w + 2
    x -= w + 2
    cv.box(x - 1, 1, w + 2, 10, 0)
    cv.text(PRIMARY, x, 10, clock)
    fx, fw_ = width - 3 - right, right + 3
    cv.rframe(fx, 0, fw_, 13)
    cv.line(fx + fw_ - 2, 1, fx + fw_ - 2, 11, 1)
    cv.line(fx + 1, 11, fx + fw_ - 2, 11, 1)
    x, left = 2, 0
    for rel, iw in (('StatusBar/SDcardMounted_11x8.png', 11), ('StatusBar/Bluetooth_Connected_16x8.png', 16)):
        cv.box(x - 1, 1, iw + 2, 10, 0)
        cv.icon(x, 2, rel)
        left += iw + 2
        x += iw + 2
    cv.rframe(0, 0, left + 3, 13)
    cv.line(left + 1, 1, left + 1, 11, 1)
    cv.line(1, 11, left + 1, 11, 1)


def banner_desktop():
    """1: the whole banner is a Flipper screen at 5x; the dolphin says the name."""
    img = Image.new('RGB', (W, H), BLACK)
    cv = Canvas(img, 0, 0, 5, paper=FLIPPER)
    cv.box(0, 0, 144, 64, 0)
    cv.ox = (W - 128 * 5) // 2
    scene(cv, 'L1_Laptop_128x51', 0)
    status_bar(cv, 128)
    bubble(cv, 60, 18, 'Flipper Face\nfor Pebble', 'left')
    # side margins: plain LCD orange
    ImageDraw.Draw(img).rectangle((0, 0, cv.ox - 1, H), fill=FLIPPER)
    ImageDraw.Draw(img).rectangle((cv.ox + 640, 0, W, H), fill=FLIPPER)
    return img


def banner_watches():
    """2: the three watches with store screenshots, the name above, on Flipper's dark grey."""
    img = Image.new('RGB', (W, H), (28, 28, 28))
    cv = Canvas(img, 0, 0, 3, ink=FLIPPER, paper=(28, 28, 28))
    title = 'Flipper Face'
    cv.text(PRIMARY, (W // 3 - str_width(PRIMARY, title)) // 2, 16, title)
    shots = 'store/screenshots'
    specs = [('flint_2_hacking.png', 144, 168), ('emery_3_mad_fist.png', 200, 228),
             ('gabbro_4_cry.png', 260, 260)]
    scale = 0.95
    total = sum(int(w * scale) for _, w, _ in specs) + 2 * 40
    x = (W - total) // 2
    base = H - 12
    for name, w, h in specs:
        shot = Image.open(os.path.join(shots, name)).convert('RGB')
        sw, sh = int(w * scale), int(h * scale)
        shot = shot.resize((sw, sh), Image.LANCZOS)
        y = base - sh
        d = ImageDraw.Draw(img)
        pad = 8
        if 'gabbro' in name:
            d.ellipse((x - pad, y - pad, x + sw + pad, y + sh + pad), fill=(60, 60, 60))
            mask = Image.new('L', (sw, sh), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, sw - 1, sh - 1), fill=255)
            img.paste(shot, (x, y), mask)
        else:
            d.rounded_rectangle((x - pad, y - pad, x + sw + pad, y + sh + pad), 14, fill=(60, 60, 60))
            img.paste(shot, (x, y))
        x += sw + 40
    return img


def banner_close_up():
    """3: Furippa's face huge on the left, the name in big Flipper type on the right."""
    img = Image.new('RGB', (W, H), ORANGE)
    cv = Canvas(img, -10, 0, 5)
    w, h, data = frame_bits('L1_Furippa1_128x64', 0)
    cv.bits(0, 0, 76, 64, data, 'ink', stride=(w + 7) // 8)
    t = Canvas(img, 0, 0, 6)
    tx = (W - 6 * str_width(PRIMARY, 'Flipper')) - 40
    t.ox = tx
    t.text(PRIMARY, 0, 20, 'Flipper')
    t2 = Canvas(img, 0, 0, 6)
    t2.ox = W - 6 * str_width(PRIMARY, 'Face') - 40
    t2.text(PRIMARY, 0, 34, 'Face')
    s = Canvas(img, 0, 0, 3)
    sub = 'for Pebble'
    s.ox = W - 3 * str_width(SECONDARY, sub) - 40
    s.text(SECONDARY, 0, 96, sub)
    return img


def banner_strip():
    """4: four scenes in a row like a film strip, the name in a Flipper bubble."""
    img = Image.new('RGB', (W, H), BLACK)
    picks = [('L1_Laptop_128x51', 0, 0), ('L2_Hacking_pc_128x64', 0, 28), ('L1_Mad_fist_128x64', 0, 0),
             ('L1_Cry_128x64', 0, 28)]
    cell_w, scale = 86, 2
    gap = (W - 4 * cell_w * scale) // 5
    for k, (anim, n, crop) in enumerate(picks):
        cv = Canvas(img, gap + k * (cell_w * scale + gap), 164, scale)
        scene(cv, anim, n, crop=min(crop + 6, 128 - cell_w), width=cell_w)
    head = Canvas(img, 0, 0, 5, ink=FLIPPER, paper=BLACK)
    title = 'Flipper Face'
    head.ox = (W - 5 * str_width(PRIMARY, title)) // 2
    head.text(PRIMARY, 0, 16, title)
    sub = Canvas(img, 0, 0, 3, ink=(200, 200, 200), paper=BLACK)
    line = 'The Flipper Zero desktop for your Pebble'
    sub.ox = (W - 3 * str_width(SECONDARY, line)) // 2
    sub.text(SECONDARY, 0, 44, line)
    return img


def banner_clock():
    """5: the face itself, widened: status bar, the Waves scene and the big clock, at 2.5x-ish."""
    img = Image.new('RGB', (W, H), ORANGE)
    cv = Canvas(img, 0, 0, 2)
    # 360 x 160 Flipper pixels at 2x fill the banner
    cv.box(0, 0, 360, 160, 0)
    sb = Canvas(img, 0, 0, 2)
    sb.ox = (W - 2 * 128) // 2
    sb.oy = 6
    status_bar(sb, 128)
    sc = Canvas(img, 0, 0, 3)
    sc.ox, sc.oy = 14, 60
    w, h, data = frame_bits('L1_Waves_128x50', 2)
    sc.bits(0, 0, 128, h, data, 'ink')
    big = Canvas(img, 0, 0, 4)
    t = '10:08'
    big.ox = W - 4 * str_width(BIG, t) - 36
    big.oy = 40
    big.text(BIG, 0, 30, t)
    date = Canvas(img, 0, 0, 3)
    dt = 'Sat 28 Nov'
    date.ox = W - 3 * str_width(PRIMARY, dt) - 40
    date.oy = 0
    date.text(PRIMARY, 0, 72, dt)
    tag = Canvas(img, 0, 0, 3)
    tg = 'Flipper Face for Pebble'
    tag.ox = W - 3 * str_width(SECONDARY, tg) - 40
    tag.text(SECONDARY, 0, 96, tg)
    return img


os.makedirs(os.path.join('store', 'banners'), exist_ok=True)
makers = [banner_desktop, banner_watches, banner_close_up, banner_strip, banner_clock]
imgs = []
for i, make in enumerate(makers, 1):
    im = make()
    assert im.size == (W, H)
    im.save(os.path.join('store', 'banners', 'banner_%d.png' % i))
    imgs.append(im)
sheet = Image.new('RGB', (W * 2 + 30, (H + 40) * 3 + 10), (45, 45, 45))
d = ImageDraw.Draw(sheet)
for k, im in enumerate(imgs + [Image.open(os.path.join('store', 'banner.png')).convert('RGB')]):
    x, y = 10 + (k % 2) * (W + 10), 10 + (k // 2) * (H + 40)
    d.text((x, y), 'banner %d' % (k + 1) if k < len(imgs) else 'current banner.png', fill=(230, 230, 230))
    sheet.paste(im, (x, y + 16))
sheet.save(os.path.join('build', 'banners.png'))
print('banners written')
