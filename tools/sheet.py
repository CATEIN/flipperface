"""Grid of screenshots with their file names: python -I tools/sheet.py <out.png> <cols> <png>..."""
import os
import sys

from PIL import Image, ImageDraw

out, cols, files = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
ims = [Image.open(f).convert('RGB') for f in files]
w = max(i.width for i in ims) + 8
h = max(i.height for i in ims) + 18
rows = (len(ims) + cols - 1) // cols
sheet = Image.new('RGB', (cols * w, rows * h), (40, 40, 40))
d = ImageDraw.Draw(sheet)
for k, (f, im) in enumerate(zip(files, ims)):
    x, y = k % cols * w, k // cols * h
    sheet.paste(im, (x, y + 14))
    d.text((x + 2, y + 2), os.path.splitext(os.path.basename(f))[0], fill=(230, 230, 230))
sheet.save(out)
