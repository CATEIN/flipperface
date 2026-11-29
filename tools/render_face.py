"""Draws the face as the watch does (a port of src/c/main.c), for store GIFs and checks.

  python -I tools/render_face.py gif <platform> <anim index> <out.gif> [bubble slot]
  python -I tools/render_face.py check <platform> <screenshot.png> [clock] [temp]
                                     (finds the matching frame; e.g. check emery shot.png 14:08 -12)

Uses the built data (flipper_face/resources/data/anim_NN.bin) and the u8g2 fonts in gen_assets.h's
source, so it needs source/fw only for the fonts and status bar. Colours are the emulator's, to match
the store screenshots. Keep in step with main.c (and settings/page.html)."""
import os
import struct
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_assets as B  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FW = os.path.join(ROOT, 'source', 'fw')
DATA = os.path.join(ROOT, 'flipper_face', 'resources', 'data')

LAYOUT = {
    'emery': dict(w=200, h=228, desk_w=100, s=2, time_s=3, date_s=2, round=False, color=True),
    'gabbro': dict(w=260, h=260, desk_w=112, s=2, time_s=2, date_s=2, round=True, color=True),
    'flint': dict(w=144, h=168, desk_w=128, s=1, time_s=2, date_s=2, round=False, color=False),
}
# What the emulator shows (and the store screenshots have): Orange paper, black ink; 2 Duo white.
PALETTE = {True: ((230, 110, 107), (0, 0, 0)), False: ((255, 255, 255), (0, 0, 0))}
OUTSIDE = (0, 0, 0)  # beyond the Round 2's circle
DESK_H = 64
INK, PAPER = 1, 0
DEG, DEG_DX = '\x7f', 4  # main.c's degree ring
ROW_GAP = 8

_src = open(os.path.join(FW, 'lib', 'u8g2', 'u8g2_fonts.c'), encoding='latin-1').read()
FONTS = {k: B.load_u8g2_font(_src, v) for k, v in B.FONTS.items()}


def font_bits(font):
    """Glyphs as (w, h, xo, yo, dx, rows of bits) like gen_assets.h."""
    return font


def round_rows(w, h):
    """The Round 2's visible span per row, read off the store screenshots: a pixel is on the
    screen if any screenshot has it not black (the face never draws ink on its outer edge)."""
    shots = [os.path.join(ROOT, 'store', 'screenshots', f)
             for f in os.listdir(os.path.join(ROOT, 'store', 'screenshots')) if f.startswith('gabbro_')]
    lit = [[False] * w for _ in range(h)]
    for f in shots:
        px = Image.open(f).convert('RGB').load()
        for y in range(h):
            for x in range(w):
                if px[x, y] != OUTSIDE:
                    lit[y][x] = True
    rows = []
    for y in range(h):
        xs = [x for x in range(w) if lit[y][x]]
        rows.append((xs[0], xs[-1]) if xs else (w, -1))
    return rows


class Face:
    def __init__(self, platform):
        self.L = LAYOUT[platform]
        self.platform = platform
        w, h = self.L['w'], self.L['h']
        self.fb = [[PAPER] * w for _ in range(h)]
        self.rows = round_rows(w, h) if self.L['round'] else [(0, w - 1)] * h
        self.ink, self.fill = B.status_bar(FW, self.L['desk_w'])
        self.icons = {}
        for rel in B.ICONS:
            self.icons[os.path.splitext(os.path.basename(rel))[0]] = B.load_bits(
                os.path.join(FW, 'assets', 'icons', rel))

    # ------------------------------------------------ canvas (main.c)
    def canvas_set(self, ox, oy, scale, w, h):
        self.ox, self.oy, self.sc = ox, oy, scale
        self.cx0, self.cy0, self.cx1, self.cy1 = 0, 0, w, h

    def fill_rect(self, x0, y0, w, h, color):
        y1, x1 = min(y0 + h, self.L['h']), x0 + w
        for y in range(max(0, y0), y1):
            a, b = max(x0, self.rows[y][0]), min(x1 - 1, self.rows[y][1])
            row = self.fb[y]
            for x in range(a, b + 1):
                row[x] = color

    def dot(self, x, y, c):
        if x < self.cx0 or y < self.cy0 or x >= self.cx1 or y >= self.cy1:
            return
        self.fill_rect(self.ox + x * self.sc, self.oy + y * self.sc, self.sc, self.sc, c)

    def box(self, x, y, w, h, c):
        if x < self.cx0:
            w -= self.cx0 - x
            x = self.cx0
        if y < self.cy0:
            h -= self.cy0 - y
            y = self.cy0
        if x + w > self.cx1:
            w = self.cx1 - x
        if y + h > self.cy1:
            h = self.cy1 - y
        if w <= 0 or h <= 0:
            return
        self.fill_rect(self.ox + x * self.sc, self.oy + y * self.sc, w * self.sc, h * self.sc, c)

    def line(self, x0, y0, x1, y1, c):
        dx, sx = abs(x1 - x0), 1 if x0 < x1 else -1
        dy, sy = -abs(y1 - y0), 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.dot(x0, y0, c)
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
        self.box(x + 1, y, w - 2, 1, INK)
        self.box(x + 1, y + h - 1, w - 2, 1, INK)
        self.box(x, y + 1, 1, h - 2, INK)
        self.box(x + w - 1, y + 1, 1, h - 2, INK)

    def bits(self, x, y, w, h, stride, sx, data, mode):
        for r in range(h):
            for c in range(w):
                bx = sx + c
                on = data[r * stride + bx // 8] >> (bx % 8) & 1
                if mode == 'solid':
                    self.dot(x + c, y + r, INK if on else PAPER)
                elif on:
                    self.dot(x + c, y + r, INK if mode == 'ink' else PAPER)

    def icon(self, x, y, name, mode):
        w, h, data = self.icons[name]
        self.bits(x, y, w, h, (w + 7) // 8, 0, data, mode)

    # ------------------------------------------------ text
    @staticmethod
    def str_width(f, s):
        w, last, last_deg = 0, None, False
        for ch in s.split('\n')[0]:
            if ch == DEG:
                w += DEG_DX
                last, last_deg = None, True
                continue
            g = f['glyphs'].get(ord(ch))
            if not g:
                continue
            w += g[4]
            last, last_deg = g, False
        if last and last[0]:
            w += last[0] + last[2] - last[4]
        if last_deg:
            w -= DEG_DX - 3
        return w

    def draw_str(self, f, x, y, s, c):
        for ch in s.split('\n')[0]:
            if ch == DEG:
                top = y - f['ascent']
                for dx, dy in ((1, 0), (0, 1), (2, 1), (1, 2)):
                    self.dot(x + dx, top + dy, c)
                x += DEG_DX
                continue
            g = f['glyphs'].get(ord(ch))
            if not g:
                continue
            w, h, xo, yo, dx, px = g
            top = y - (h + yo)
            for yy in range(h):
                for xx in range(w):
                    if px[yy * w + xx]:
                        self.dot(x + xo + xx, top + yy, c)
            x += dx

    # ------------------------------------------------ face
    def bubble_str(self, x, y, text, ah, av):
        f = FONTS['FONT_SECONDARY']
        fh = f['max_h'] + 1
        lines = text.split('\n')
        sw = max(self.str_width(f, l) for l in lines)
        fw, fhh = sw + 8, fh * len(lines) + 4
        lo, hi = (4 if ah == 0 else 0), self.L['desk_w'] - fw - (4 if ah == 1 else 0)
        x = max(lo, min(x, hi))
        fx, fy = x, y
        self.box(fx + 1, fy + 1, fw - 2, fhh - 2, PAPER)
        self.rframe(fx, fy, fw, fhh)
        ty = y - 1 + fh
        for l in lines:
            self.draw_str(f, x + 4, ty, l, INK)
            ty += fh
        my, mx = fy + (fhh - 1) // 2, fx + (fw - 1) // 2
        if ah == 0 and av == 0:
            p = (fx, fy, fx - 4, fy, fx, fy + 4)
            self.box(p[2] + 2, p[3] + 1, 2, 2, PAPER)
        elif ah == 0 and av == 2:
            p = (fx, my - 4, fx - 4, my, fx, my + 4)
            self.box(p[2] + 2, p[3] - 2, 2, 5, PAPER)
            self.dot(p[2] + 1, p[3], PAPER)
        elif ah == 0 and av == 1:
            p = (fx, fy + fhh - 5, fx - 4, fy + fhh - 1, fx, fy + fhh - 1)
            self.box(p[2] + 2, p[3] - 2, 2, 2, PAPER)
        elif ah == 1 and av == 0:
            p = (fx + fw - 1, fy, fx + fw + 3, fy, fx + fw - 1, fy + 4)
            self.box(p[2] - 3, p[3] + 1, 2, 2, PAPER)
        elif ah == 1 and av == 2:
            p = (fx + fw - 1, my - 4, fx + fw + 3, my, fx + fw - 1, my + 4)
            self.box(p[2] - 3, p[3] - 2, 2, 5, PAPER)
            self.dot(p[2] - 1, p[3], PAPER)
        elif ah == 1 and av == 1:
            p = (fx + fw - 1, fy + fhh - 5, fx + fw + 3, fy + fhh - 1, fx + fw - 1, fy + fhh - 1)
            self.box(p[2] - 3, p[3] - 2, 2, 2, PAPER)
        elif ah == 2 and av == 0:
            p = (mx - 4, fy, mx, fy - 4, mx + 4, fy)
            self.box(p[2] - 2, p[3] + 2, 5, 2, PAPER)
            self.dot(p[2], p[3] + 1, PAPER)
        else:
            p = (mx - 4, fy + fhh - 1, mx, fy + fhh + 3, mx + 4, fy + fhh - 1)
            self.box(p[2] - 2, p[3] - 3, 5, 2, PAPER)
            self.dot(p[2], p[3] - 1, PAPER)
        x1, y1, x2, y2, x3, y3 = p
        self.line(x3, y3, x1, y1, PAPER)
        self.line(x1, y1, x2, y2, INK)
        self.line(x2, y2, x3, y3, INK)

    def status_frame(self, x, w):
        self.rframe(x, 0, w, 13)
        self.line(x + w - 2, 1, x + w - 2, 11, INK)
        self.line(x + 1, 11, x + w - 2, 11, INK)

    def status_bar(self, clock, battery, connected):
        W = self.L['desk_w']
        self.bits(0, 0, W, 11, (W + 7) // 8, 0, self.fill, 'paper')
        self.bits(0, 0, W, 11, (W + 7) // 8, 0, self.ink, 'ink')
        x, right = W - 1, 0
        w = 26
        right += w + 2
        x -= w + 2
        self.box(x - 1, 1, w + 2, 10, PAPER)
        self.icon(x, 2, 'Battery_26x8', 'solid')
        self.box(x + 2, 4, (battery + 4) // 5, 4, INK)
        w = self.str_width(FONTS['FONT_PRIMARY'], clock) - 1 + (1 if clock[-1] == '1' else 0)
        right += w + 2
        x -= w + 2
        self.box(x - 1, 1, w + 2, 10, PAPER)
        self.draw_str(FONTS['FONT_PRIMARY'], x, 10, clock, INK)
        self.status_frame(W - 3 - right, right + 3)
        x, left = 2, 0
        for name in ('SDcardMounted_11x8', 'Bluetooth_Connected_16x8' if connected else 'Bluetooth_Idle_5x8'):
            w = self.icons[name][0]
            self.box(x - 1, 1, w + 2, 10, PAPER)
            self.icon(x, 2, name, 'solid')
            left += w + 2
            x += w + 2
        self.status_frame(0, left + 3)

    def draw_left(self, f, x, y, scale, s):
        w = self.str_width(f, s)
        self.canvas_set(x, y, scale, w + 2, f['max_h'] + 4)
        self.cx0, self.cy0 = -2, -4
        self.draw_str(f, 0, f['ascent'], s, INK)

    def draw_centered(self, f, cx, y, scale, s):
        self.draw_left(f, cx - self.str_width(f, s) * scale // 2, y, scale, s)

    def draw_date_row(self, date, short_date, temp, left, right, y, spread):
        """main.c's draw_date_row()."""
        f, S = FONTS['FONT_PRIMARY'], self.L['date_s']
        if not temp:
            self.draw_centered(f, (left + right) // 2, y, S, date)
            return
        t = temp + DEG
        tw = self.str_width(f, t) * S
        if (self.str_width(f, date) + ROW_GAP) * S + tw > right - left:
            date = short_date
        dw = self.str_width(f, date) * S
        if spread:
            self.draw_left(f, left, y, S, date)
            self.draw_left(f, right - tw, y, S, t)
        else:
            x = (left + right - (dw + ROW_GAP * S + tw)) // 2
            self.draw_left(f, x, y, S, date)
            self.draw_left(f, x + dw + ROW_GAP * S, y, S, t)

    def draw(self, anim, frame_bits, bubble, clock='10:08', date='Sat 28 Nov', battery=80, temp='',
             short_date=None):
        short_date = short_date or ' '.join(date.split()[:2])
        L = self.L
        w, h = L['w'], L['h']
        self.fill_rect(0, 0, w, h, PAPER)
        dpw, dph = L['desk_w'] * L['s'], DESK_H * L['s']
        big, prim = FONTS['FONT_BIG_NUMBERS'], FONTS['FONT_PRIMARY']
        if L['round']:
            desk_y = (h - dph) // 2
            th = big['ascent'] * L['time_s']
            self.draw_centered(big, w // 2, desk_y - th - 10, L['time_s'], clock)
            self.draw_date_row(date, short_date, temp, 36, w - 36, desk_y + dph + 10, False)
        else:
            desk_y = 4 if L['color'] else 2
            below = desk_y + dph
            th, dh = big['ascent'] * L['time_s'], prim['ascent'] * L['date_s']
            gap = (h - below - th - dh) // 3
            self.draw_centered(big, w // 2, below + gap, L['time_s'], clock)
            margin = max(6, (w - dpw) // 2)
            self.draw_date_row(date, short_date, temp, margin, w - margin, below + gap * 2 + th, True)
        self.canvas_set((w - dpw) // 2, desk_y, L['s'], L['desk_w'], DESK_H)
        self.box(0, 0, L['desk_w'], DESK_H, PAPER)
        self.bits(0, DESK_H - anim['h'], L['desk_w'], anim['h'], 16, anim['crop'], frame_bits, 'solid')
        if bubble:
            self.bubble_str(bubble['x'] - anim['crop'], bubble['y'], bubble['text'], bubble['ah'], bubble['av'])
        self.status_bar(clock, battery, True)

    def image(self):
        paper, ink = PALETTE[self.L['color']]
        im = Image.new('RGB', (self.L['w'], self.L['h']), OUTSIDE)
        px = im.load()
        for y, row in enumerate(self.fb):
            a, b = self.rows[y]
            for x in range(a, b + 1):
                px[x, y] = ink if row[x] else paper
        return im


# ------------------------------------------------ animation (main.c's port of Flipper's view)
def load_anim(index, desk_w):
    d = open(os.path.join(DATA, 'anim_%02d.bin' % index), 'rb').read()
    a = dict(w=d[0], h=d[1], n=d[2], passive=d[3], active=d[4], cycles=d[5], rate=d[6], focus=d[13])
    order_len, nb = d[10], d[14]
    pos = 16
    a['order'] = list(d[pos:pos + order_len])
    pos += order_len
    offs = struct.unpack('<%dI' % (a['n'] + 1), d[pos:pos + 4 * (a['n'] + 1)])
    pos += 4 * (a['n'] + 1)
    bubbles = []
    for i in range(nb):
        slot, x, y, ah, av, start, end, ln = struct.unpack('<BbbBBBBB', d[pos:pos + 8])
        text = d[pos + 8:pos + 8 + ln].decode('ascii')
        bubbles.append(dict(slot=slot, x=x, y=y, ah=ah, av=av, start=start, end=end, text=text, next=-1))
        for j in range(i - 1, -1, -1):
            if bubbles[j]['slot'] == slot:
                if bubbles[j]['next'] < 0:
                    bubbles[j]['next'] = i
                break
        pos += 8 + ln
    a['bubbles'] = bubbles
    size = (a['w'] + 7) // 8 * a['h']
    frames = []
    for i in range(a['n']):
        f = B.unlzss(d[pos + offs[i]:pos + offs[i + 1]], size)
        if i:
            f = bytes(x ^ y for x, y in zip(frames[0], f))
        frames.append(f)
    a['frames'] = frames
    crop = a['focus'] - desk_w // 2
    a['crop'] = max(0, min(a['w'] - desk_w, crop))
    return a


def frame_sequence(a, slot, passive_ticks=4, tail_ticks=4):
    """(frame bits, bubble) per tick: a few passive frames, a flick, the active run, back to passive.
    `slot` picks which bubble sequence plays (Flipper picks at random)."""
    seq = []
    cur, cycle, shift = 0, 0, 0
    bubble = -1
    heads = [i for i, b in enumerate(a['bubbles'])
             if all(a['bubbles'][j]['slot'] != b['slot'] for j in range(i))]
    active_heads = [i for i in heads if a['bubbles'][i]['start'] >= a['passive']]

    def index():
        i = cur if cur < a['passive'] else (cur - a['passive']) % a['active'] + a['passive']
        return a['order'][i]

    def shown():
        if bubble >= 0:
            b = a['bubbles'][bubble]
            if b['start'] <= cur <= b['end']:
                return b
        return None

    for _ in range(passive_ticks):
        seq.append((a['frames'][index()], shown()))
        cur = (cur + 1) % a['passive']
    if a['active']:
        shift = 2  # the flick: Flipper's ACTIVE_SHIFT ticks first
        while shift:
            seq.append((a['frames'][index()], shown()))
            shift -= 1
            if shift:
                cur = (cur + 1) % a['passive']
        cur = a['passive']
        bubble = active_heads[slot % len(active_heads)] if active_heads else -1
        while True:
            seq.append((a['frames'][index()], shown()))
            cur += 1
            cycle += 0 if (cur - a['passive']) % a['active'] else 1
            if cycle >= a['cycles']:
                cur, bubble = 0, -1
                break
            if bubble >= 0 and cur > a['bubbles'][bubble]['end']:
                bubble = a['bubbles'][bubble]['next']
    for _ in range(tail_ticks):
        seq.append((a['frames'][index()], shown()))
        cur = (cur + 1) % a['passive']
    return seq


def make_gif(platform, index, out, slot=0, temp='21'):
    face = Face(platform)
    a = load_anim(index, face.L['desk_w'])
    frames = []
    for bits, bubble in frame_sequence(a, slot):
        face.draw(a, bits, bubble, temp=temp)
        frames.append(face.image())
    ms = 1000 // (a['rate'] or 2)
    pal = [frames[0].quantize(colors=4, method=Image.Quantize.MEDIANCUT)]
    conv = [f.quantize(palette=pal[0], dither=Image.Dither.NONE) for f in frames]
    conv[0].save(out, save_all=True, append_images=conv[1:], duration=ms, loop=0, optimize=False,
                 disposal=1)
    return len(frames)


def check(platform, shot, clock='10:08', temp=''):
    """Best match between a screenshot and any frame/bubble state the renderer can draw."""
    face = Face(platform)
    target = Image.open(shot).convert('RGB')
    tp = target.load()
    best = None
    for index in range(len(B.ANIMS)):
        a = load_anim(index, face.L['desk_w'])
        states = [(f, None) for f in a['frames']]
        for slot in range(4):
            states += [s for s in frame_sequence(a, slot) if s[1]]
        for bits, bubble in states:
            face.draw(a, bits, bubble, clock=clock, temp=temp)
            im = face.image().load()
            diff = sum(1 for y in range(face.L['h']) for x in range(face.L['w']) if im[x, y] != tp[x, y])
            if best is None or diff < best[0]:
                best = (diff, index, bubble['text'] if bubble else None)
                if diff == 0:
                    return best
    return best


if __name__ == '__main__':
    if sys.argv[1] == 'gif':
        n = make_gif(sys.argv[2], int(sys.argv[3]), sys.argv[4], int(sys.argv[5]) if len(sys.argv) > 5 else 0)
        print('%s: %d frames' % (sys.argv[4], n))
    else:  # check <platform> <shot> [clock] [temp]
        print(check(*sys.argv[2:]))
