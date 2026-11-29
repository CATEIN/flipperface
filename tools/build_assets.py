"""Convert Flipper Zero firmware assets into Pebble watchface data.

Usage: python -I tools/build_assets.py <flipperzero-firmware dir> <pebble project dir>

Reads, from the official firmware repo (github.com/flipperdevices/flipperzero-firmware):
  assets/dolphin/{external,internal}/<anim>/frame_N.png + meta.txt   desktop dolphin animations
  assets/icons/StatusBar/*.png                                        status bar art
  lib/u8g2/u8g2_fonts.c                                               the four Flipper UI fonts
Writes:
  <project>/resources/data/anim_NN.bin   one resource per animation (format below)
  <project>/src/c/gen_assets.h            fonts, icons and the animation table as C arrays
  <project>/src/pkjs/flipper_data.js      the same data, for the settings page's preview
  <project>/package.json media list       (only the "resources" -> "media" entries)

anim_NN.bin, little endian:
  u8 w, u8 h, u8 n_frames (unique pngs), u8 passive, u8 active, u8 active_cycles, u8 frame_rate,
  u8 active_cooldown, u16 duration, u8 order_len, u8 ink_x0, u8 ink_x1, u8 focus_x, u8 n_bubbles, u8 pad
  u8 order[order_len]
  u32 frame_offset[n_frames + 1]          from the start of the frame data
  bubbles: u8 slot, i8 x, i8 y, u8 align_h, u8 align_v, u8 start, u8 end, u8 len, char text[len]
  frame data: frame 0 LZSS, frame i > 0 LZSS of (frame i XOR frame 0)
Bitmaps are rows of ceil(w/8) bytes, bit (x % 8) of byte x / 8 set = black pixel (as Flipper's XBM).

LZSS: a flag byte covers the next 8 items, LSB first. Flag 1: one literal byte. Flag 0: two bytes
b0 b1, offset = (b0 | (b1 & 7) << 8) + 1 back into the output, length = (b1 >> 3) + 3.
"""
import ast
import base64
import json
import os
import re
import sys

from PIL import Image

# Desktop animations to ship (all of Flipper's external set is ~700 KB packed, too big for a watchface).
ANIMS = [
    'external/L1_Waves_128x50',
    'external/L1_Sleep_128x64',
    'external/L1_Laptop_128x51',
    'external/L1_Read_books_128x64',
    'external/L1_Recording_128x51',
    'external/L1_Painting_128x64',
    'external/L2_Hacking_pc_128x64',
    'external/L2_Soldering_128x64',
    'external/L1_Boxing_128x64',
    'external/L1_Mad_fist_128x64',
    'external/L1_Leaving_sad_128x64',
    'external/L1_Cry_128x64',
    'external/L1_Furippa1_128x64',
    'external/L2_Furippa2_128x64',
    'external/L3_Furippa3_128x64',
    'external/L3_Lab_research_128x54',
    'external/L3_Hijack_radio_128x64',
    'external/L1_Mods_128x64',
    'external/L2_Wake_up_128x64',
    'external/L2_Dj_128x64',
    'internal/L1_Tv_128x47',
    'internal/L1_BadBattery_128x47',  # shown when the watch battery is low; keep it last
]

# Where to centre the crop on narrow screens (Time 2 shows 100 of the 128 columns, Round 2 112):
# the x the dolphin is centred on, read off tools/crop_sheet.py's sheet. Others use the ink centroid.
# 50 or less: show the left edge; 78 or more: show the right edge (on both watches).
FOCUS = {
    'L1_Waves_128x50': 90,          # dolphin x 62-117
    'L1_Sleep_128x64': 50,          # too long to fit: keep the head
    'L1_Laptop_128x51': 50,         # dolphin x 17-50, laptop to 80
    'L1_Read_books_128x64': 80,     # dolphin x 88-127
    'L1_Recording_128x51': 50,      # dolphin x 0-55
    'L1_Painting_128x64': 50,       # dolphin x 0-72
    'L2_Hacking_pc_128x64': 80,     # dolphin x 80-127
    'L1_Mad_fist_128x64': 50,       # dolphin x 2-55
    'L1_Cry_128x64': 80,            # dolphin x 75-127
    'L1_Furippa1_128x64': 50,       # face x 0-70
    'L2_Furippa2_128x64': 50,
    'L3_Furippa3_128x64': 50,
    'L3_Lab_research_128x54': 50,   # dolphin x 2-90
    'L3_Hijack_radio_128x64': 80,   # dolphin x 78-127
    'L1_Tv_128x47': 80,             # dolphin x 80-127
    'L1_BadBattery_128x47': 80,     # Ms. Battery x 72-125
}

FONTS = {
    'FONT_PRIMARY': 'u8g2_font_helvB08_tr',
    'FONT_SECONDARY': 'u8g2_font_haxrcorp4089_tr',
    'FONT_KEYBOARD': 'u8g2_font_profont11_mr',
    'FONT_BIG_NUMBERS': 'u8g2_font_profont22_tn',
}

ICONS = [
    'StatusBar/Background_128x11.png',
    'StatusBar/Battery_26x8.png',
    'StatusBar/Bluetooth_Connected_16x8.png',
    'StatusBar/Bluetooth_Idle_5x8.png',
    'StatusBar/Charging-lightning_9x10.png',
    'StatusBar/Charging-lightning_mask_9x10.png',
    'StatusBar/SDcardMounted_11x8.png',
    'StatusBar/Muted_8x8.png',
]

ALIGN = {'Left': 0, 'Right': 1, 'Top': 0, 'Bottom': 1, 'Center': 2}


# ---------------------------------------------------------------- bitmaps

def load_bits(path):
    im = Image.open(path).convert('RGBA')
    w, h = im.size
    px = im.load()
    stride = (w + 7) // 8
    bits = bytearray(stride * h)
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a > 127 and r + g + b < 384:
                bits[y * stride + x // 8] |= 1 << (x % 8)
    return w, h, bytes(bits)


def lzss(data):
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        flag_pos = len(out)
        out.append(0)
        flags = 0
        for bit in range(8):
            if i >= n:
                break
            best_len, best_off = 0, 0
            for j in range(max(0, i - 2048), i):
                length = 0
                while length < 34 and i + length < n and data[j + length] == data[i + length]:
                    length += 1
                if length > best_len:
                    best_len, best_off = length, i - j
                    if length == 34:
                        break
            if best_len >= 3:
                off = best_off - 1
                out.append(off & 0xFF)
                out.append((off >> 8) | ((best_len - 3) << 3))
                i += best_len
            else:
                flags |= 1 << bit
                out.append(data[i])
                i += 1
        out[flag_pos] = flags
    return bytes(out)


def unlzss(data, size):
    out = bytearray()
    i = 0
    while len(out) < size:
        flags = data[i]
        i += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if flags >> bit & 1:
                out.append(data[i])
                i += 1
            else:
                off = (data[i] | (data[i + 1] & 7) << 8) + 1
                length = (data[i + 1] >> 3) + 3
                i += 2
                for _ in range(length):
                    out.append(out[-off])
    return bytes(out)


# ---------------------------------------------------------------- animations

def parse_meta(text):
    lines = [l.strip() for l in text.splitlines()]
    meta, bubbles, cur = {}, [], None
    for line in lines:
        if ':' not in line:
            continue
        k, v = line.split(':', 1)
        k, v = k.strip(), v.strip()
        if k == 'Slot':
            cur = {'slot': int(v)}
            bubbles.append(cur)
        elif cur is not None and k in ('X', 'Y', 'Text', 'AlignH', 'AlignV', 'StartFrame', 'EndFrame'):
            cur[k] = v
        else:
            meta[k] = v
    return meta, bubbles


def focus_x(rel, path):
    """FOCUS's value for the animation, or the centroid of its ink over every frame."""
    name = rel.split('/')[1]
    if name in FOCUS:
        return FOCUS[name]
    total = weighted = 0
    for f in os.listdir(path):
        if not f.endswith('.png'):
            continue
        w, h, bits = load_bits(os.path.join(path, f))
        stride = (w + 7) // 8
        for y in range(h):
            for x in range(w):
                if bits[y * stride + x // 8] >> (x % 8) & 1:
                    total += 1
                    weighted += x
    return round(weighted / total) if total else 64


def build_anim(rel, path):
    meta, bubbles = parse_meta(open(os.path.join(path, 'meta.txt'), encoding='utf-8').read())
    w, h = int(meta['Width']), int(meta['Height'])
    order = [int(x) for x in meta['Frames order'].split()]
    passive, active = int(meta['Passive frames']), int(meta['Active frames'])
    assert len(order) == passive + active, path
    n = max(order) + 1
    frames = []
    for i in range(n):
        fw, fh, bits = load_bits(os.path.join(path, 'frame_%d.png' % i))
        assert (fw, fh) == (w, h), (path, i)
        frames.append(bits)
    stride = (w + 7) // 8
    # ink extents over every frame, for cropping on narrow screens
    cols = [0] * w
    for bits in frames:
        for y in range(h):
            for x in range(w):
                if bits[y * stride + x // 8] >> (x % 8) & 1:
                    cols[x] += 1
    xs = [x for x in range(w) if cols[x]]
    x0, x1 = (xs[0], xs[-1]) if xs else (0, w - 1)
    total = sum(cols)
    cx = focus_x(rel, path)

    blobs = [lzss(frames[0])]
    for bits in frames[1:]:
        blobs.append(lzss(bytes(a ^ b for a, b in zip(frames[0], bits))))
    for i, blob in enumerate(blobs):
        ref = frames[i] if i == 0 else bytes(a ^ b for a, b in zip(frames[0], frames[i]))
        assert unlzss(blob, len(ref)) == ref

    out = bytearray()
    out += bytes([w, h, n, passive, active, int(meta['Active cycles']), int(meta['Frame rate']),
                  int(meta['Active cooldown'])])
    out += int(meta['Duration']).to_bytes(2, 'little')
    out += bytes([len(order), x0, x1, cx, len(bubbles), 0])
    out += bytes(order)
    off = 0
    for blob in blobs:
        out += off.to_bytes(4, 'little')
        off += len(blob)
    out += off.to_bytes(4, 'little')
    for b in bubbles:
        text = b['Text'].replace('\\n', '\n').encode('ascii')
        out += bytes([b['slot'], int(b['X']) & 0xFF, int(b['Y']) & 0xFF, ALIGN[b['AlignH']],
                      ALIGN[b['AlignV']], int(b['StartFrame']), int(b['EndFrame']), len(text)])
        out += text
    for blob in blobs:
        out += blob
    return bytes(out), meta


# ---------------------------------------------------------------- u8g2 fonts

class Bits:
    def __init__(self, data, pos):
        self.data, self.byte, self.bit = data, pos, 0

    def get(self, cnt):
        val = 0
        for i in range(cnt):
            if self.data[self.byte] >> self.bit & 1:
                val |= 1 << i
            self.bit += 1
            if self.bit == 8:
                self.bit = 0
                self.byte += 1
        return val

    def sget(self, cnt):
        return self.get(cnt) - (1 << (cnt - 1))


def load_u8g2_font(src, name):
    m = re.search(r'const uint8_t ' + name + r'\[(\d+)\][^=]*=((?:\s*"(?:[^"\\]|\\.)*")+)\s*;', src)
    data = b''.join(ast.literal_eval('b' + s) for s in re.findall(r'"(?:[^"\\]|\\.)*"', m.group(2)))
    assert len(data) + 1 == int(m.group(1)), (name, len(data))  # + the literal's NUL
    hdr = data[:23]
    cnt, bbx_mode, b0, b1, bw, bh, bx, by, bd = hdr[:9]
    max_w, max_h = hdr[9], hdr[10]
    ascent_A = hdr[13] - 256 if hdr[13] > 127 else hdr[13]
    glyphs = {}
    pos = 23
    while pos < len(data):
        enc, jump = data[pos], data[pos + 1]
        if jump == 0:
            break
        r = Bits(data, pos + 2)
        w, h = r.get(bw), r.get(bh)
        xo, yo, dx = r.sget(bx), r.sget(by), r.sget(bd)
        px = []
        while len(px) < w * h:
            a, b = r.get(b0), r.get(b1)
            while True:
                px += [0] * a + [1] * b
                if r.get(1) == 0:
                    break
        px = px[:w * h]
        glyphs[enc] = (w, h, xo, yo, dx, px)
        pos += jump
    return {'glyphs': glyphs, 'max_h': max_h, 'ascent': ascent_A}


def b64(data):
    return base64.b64encode(bytes(data)).decode('ascii')


def display_name(rel):
    name = rel.split('/')[1]
    name = re.sub(r'^L\d_', '', name)
    name = re.sub(r'_\d+x\d+$', '', name)
    name = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', name)
    return name.replace('_', ' ')


def font_c(cname, font):
    """The font as C arrays, and as a dict for the settings page."""
    lines = []
    bitmap = bytearray()
    table = []
    js_table = []
    for c in range(32, 127):
        if c not in font['glyphs']:
            table.append('{0,0,0,0,0,0}')
            js_table.append([0, 0, 0, 0, 0, 0])
            continue
        w, h, xo, yo, dx, px = font['glyphs'][c]
        stride = (w + 7) // 8
        off = len(bitmap)
        for y in range(h):
            row = bytearray(stride)
            for x in range(w):
                if px[y * w + x]:
                    row[x // 8] |= 1 << (x % 8)
            bitmap += row
        table.append('{%d,%d,%d,%d,%d,%d}' % (w, h, xo, yo, dx, off))
        js_table.append([w, h, xo, yo, dx, off])
    lines.append('static const uint8_t %s_BITS[] = {%s};' % (cname, ','.join(str(b) for b in bitmap)))
    lines.append('static const FGlyph %s_GLYPHS[95] = {%s};' % (cname, ','.join(table)))
    lines.append('static const FFont %s = {%s_GLYPHS, %s_BITS, %d, %d};' % (
        cname, cname, cname, font['max_h'], font['ascent']))
    js = {'height': font['max_h'], 'ascent': font['ascent'], 'glyphs': js_table, 'bits': b64(bitmap)}
    return '\n'.join(lines), js


STATUS_WIDTHS = (128, 112, 100)
# White boxes gui_redraw_status_bar() paints under Background_128x11 (x, y, w, h).
STATUS_FILL = ((1, 1, 9, 7), (7, 3, 58, 6), (61, 1, 32, 7), (89, 3, 38, 6))


def status_bar(fw, width):
    """Background_128x11 (ink) and its white underlay (fill), narrowed to `width` by dropping
    columns that repeat their left neighbour, always from the longest such run."""
    w, h, bits = load_bits(os.path.join(fw, 'assets', 'icons', 'StatusBar', 'Background_128x11.png'))
    ink = [[bits[y * 16 + x // 8] >> (x % 8) & 1 for y in range(h)] for x in range(w)]
    fill = [[0] * h for _ in range(w)]
    for bx, by, bw, bh in STATUS_FILL:
        for x in range(bx, bx + bw):
            for y in range(by, by + bh):
                fill[x][y] = 1
    cols = [(tuple(i), tuple(f)) for i, f in zip(ink, fill)]
    while len(cols) > width:
        runs, start = [], 0
        for x in range(1, len(cols) + 1):
            if x == len(cols) or cols[x] != cols[start]:
                runs.append((x - start, start))
                start = x
        length, start = max(runs)
        del cols[start + length // 2]
    stride = (width + 7) // 8
    out_ink, out_fill = bytearray(stride * h), bytearray(stride * h)
    for x, (i, f) in enumerate(cols):
        for y in range(h):
            out_ink[y * stride + x // 8] |= i[y] << (x % 8)
            out_fill[y * stride + x // 8] |= f[y] << (x % 8)
    return bytes(out_ink), bytes(out_fill)


def preview_fonts(src, path):
    """Draw a sample line in each font (4x) to check the decoder."""
    im = Image.new('L', (160, 26 * len(FONTS)), 255)
    for row, uname in enumerate(FONTS.values()):
        font = load_u8g2_font(src, uname)
        x, base = 2, row * 26 + 20
        for ch in '12:34 Sat 28 Nov ?!' if 'tn' not in uname else '12:34 09-87':
            g = font['glyphs'].get(ord(ch))
            if not g:
                continue
            w, h, xo, yo, dx, px = g
            top = base - (h + yo)
            for yy in range(h):
                for xx in range(w):
                    if px[yy * w + xx]:
                        im.putpixel((x + xo + xx, top + yy), 0)
            x += dx
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.resize((im.width * 4, im.height * 4), Image.NEAREST).save(path)


# ---------------------------------------------------------------- main

def main():
    fw, proj = sys.argv[1], sys.argv[2]
    data_dir = os.path.join(proj, 'resources', 'data')
    os.makedirs(data_dir, exist_ok=True)
    media = []
    table = []
    js = {'anims': [], 'fonts': {}, 'icons': {}}
    total = 0
    for i, rel in enumerate(ANIMS):
        blob, meta = build_anim(rel, os.path.join(fw, 'assets', 'dolphin', rel))
        fname = 'anim_%02d.bin' % i
        open(os.path.join(data_dir, fname), 'wb').write(blob)
        media.append({'type': 'raw', 'name': 'ANIM_%02d' % i, 'file': 'data/' + fname})
        weight = 0 if 'BadBattery' in rel else int(meta.get('Weight', 3))
        table.append((rel.split('/')[1], weight))
        js['anims'].append({'name': display_name(rel), 'weight': weight, 'data': b64(blob)})
        total += len(blob)
        print('%-36s %6d bytes' % (rel, len(blob)))
    print('animations total %d bytes' % total)

    src = open(os.path.join(fw, 'lib', 'u8g2', 'u8g2_fonts.c'), encoding='latin-1').read()
    preview_fonts(src, os.path.join(os.path.dirname(os.path.abspath(proj)), 'build', 'fonts.png'))
    out = ['// Generated by tools/build_assets.py from the Flipper Zero firmware repo. Do not edit.',
           '// Flipper Zero assets (c) Flipper Devices Inc., GPL-3.0; fonts from u8g2 (BSD-2-Clause).',
           '#pragma once', '#include <stdint.h>', '',
           'typedef struct { uint8_t w, h; int8_t xo, yo, dx; uint16_t off; } FGlyph;',
           'typedef struct { const FGlyph *glyphs; const uint8_t *bits; uint8_t height; int8_t ascent; } FFont;',
           'typedef struct { uint8_t w, h; const uint8_t *bits; } FIcon;', '']
    for cname, uname in FONTS.items():
        c_text, js['fonts'][cname] = font_c(cname, load_u8g2_font(src, uname))
        out.append(c_text)
    out.append('')
    for rel in ICONS:
        w, h, bits = load_bits(os.path.join(fw, 'assets', 'icons', rel))
        name = 'I_' + re.sub(r'[^A-Za-z0-9]', '_', os.path.splitext(os.path.basename(rel))[0])
        out.append('static const uint8_t %s_BITS[] = {%s};' % (name, ','.join(str(b) for b in bits)))
        out.append('static const FIcon %s = {%d, %d, %s_BITS};' % (name, w, h, name))
        js['icons'][name] = {'w': w, 'h': h, 'bits': b64(bits)}
    for width in STATUS_WIDTHS:
        for name, bits in zip(('INK', 'FILL'), status_bar(fw, width)):
            cname = 'I_SB_%s_%d' % (name, width)
            out.append('static const uint8_t %s_BITS[] = {%s};' % (cname, ','.join(str(b) for b in bits)))
            out.append('static const FIcon %s = {%d, 11, %s_BITS};' % (cname, width, cname))
            js['icons'][cname] = {'w': width, 'h': 11, 'bits': b64(bits)}
    out.append('')
    out.append('#define ANIM_COUNT %d' % len(ANIMS))
    for i, rel in enumerate(ANIMS):  # ANIM_SLEEP, ANIM_DJ, ANIM_BAD_BATTERY, ...
        out.append('#define ANIM_%s %d' % (re.sub(r'\W+', '_', display_name(rel)).upper(), i))
    assert display_name(ANIMS[-1]) == 'Bad Battery'
    out.append('static const uint8_t ANIM_WEIGHTS[ANIM_COUNT] = {%s};' % ','.join(str(w) for _, w in table))
    out.append('static const uint32_t ANIM_RES[ANIM_COUNT] = {%s};' % ','.join(
        'RESOURCE_ID_ANIM_%02d' % i for i in range(len(ANIMS))))
    out.append('// ' + ', '.join('%d %s' % (i, n) for i, (n, _) in enumerate(table)))
    open(os.path.join(proj, 'src', 'c', 'gen_assets.h'), 'w', newline='\n').write('\n'.join(out) + '\n')

    js_path = os.path.join(proj, 'src', 'pkjs', 'flipper_data.js')
    os.makedirs(os.path.dirname(js_path), exist_ok=True)
    with open(js_path, 'w', newline='\n') as f:
        f.write("// Generated by tools/build_assets.py: the watch's animations, fonts and icons for the\n"
                '// settings preview. Flipper Zero assets (c) Flipper Devices Inc., GPL-3.0. Do not edit.\n')
        f.write('module.exports = ' + json.dumps(js, separators=(',', ':')) + ';\n')
    print('flipper_data.js %d bytes' % os.path.getsize(js_path))

    pkg_path = os.path.join(proj, 'package.json')
    pkg = json.load(open(pkg_path))
    # keep resources that aren't animations (the menu icon)
    others = [m for m in pkg['pebble']['resources']['media'] if not m['name'].startswith('ANIM_')]
    pkg['pebble']['resources']['media'] = others + media
    open(pkg_path, 'w', newline='\n').write(json.dumps(pkg, indent=2) + '\n')


if __name__ == '__main__':
    main()
