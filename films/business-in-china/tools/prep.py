#!/usr/bin/env python3
"""Print grade for the source montage (kino-montage STYLE.md §2):
luminance -> one percentile pair per shot -> S-curve -> ink..paper.
Writes frames/fNNNN.jpg (one per source frame, 24 fps) and shots.json.
    python3 tools/prep.py <source.mp4>
"""
import sys, json, subprocess
from pathlib import Path
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent.parent
SRC = sys.argv[1]
W, H = 716, 1280
INK = np.array([0x14, 0x12, 0x10], np.float32)
PAPER = np.array([0xED, 0xE4, 0xD0], np.float32)

raw = subprocess.run(["ffmpeg", "-v", "error", "-i", SRC, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                     capture_output=True, check=True).stdout
fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3).astype(np.float32) / 255

# replace the burned-in caption ("yeah i do business in China", fixed at y 612-670) with the new line
from PIL import ImageDraw, ImageFont, ImageFilter
CAP_Y0, CAP_Y1, CAP_X0, CAP_X1 = 606, 676, 100, 616
NEW = "“yeah i do study in China”"
FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
size = 10
while ImageFont.truetype(FONT, size + 1).getlength("“yeah i do business in China”") <= 452: size += 1
fnt = ImageFont.truetype(FONT, size)
def recaption(img):
    reg = img[CAP_Y0:CAP_Y1, CAP_X0:CAP_X1]
    # the old line, its outline and shadow: a feathered box round the text's extent
    mm = np.zeros(reg.shape[:2], bool)
    mm[8:-6, 22:-22] = True
    # fill masked pixels: per column, linear between the region's top and bottom rows
    top, bot = reg[0], reg[-1]
    w = np.linspace(0, 1, reg.shape[0])[:, None, None]
    fill = top[None] * (1 - w) + bot[None] * w
    reg = np.where(mm[..., None], fill, reg)
    pil = Image.fromarray((reg * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0))
    soft = Image.fromarray((reg * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(6))
    pil = Image.composite(soft, pil, Image.fromarray((mm * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(5)))
    full = Image.fromarray((img * 255).astype(np.uint8))
    full.paste(pil, (CAP_X0, CAP_Y0))
    d = ImageDraw.Draw(full)
    tw = fnt.getlength(NEW)
    x, y = (W - tw) / 2, 641 - size * 0.62
    d.text((x + 1, y + 2), NEW, font=fnt, fill=(40, 40, 40))
    d.text((x, y), NEW, font=fnt, fill=(250, 250, 250))
    return np.asarray(full).astype(np.float32) / 255
fr = np.stack([recaption(f) for f in fr])
n = len(fr)
lum = fr @ np.array([0.2126, 0.7152, 0.0722], np.float32)

# shot boundaries: mean abs luminance difference between neighbours (small thumbnails)
th = lum[:, ::8, ::8]
d = np.abs(np.diff(th, axis=0)).mean(axis=(1, 2))
cuts = [0] + [i + 1 for i in range(len(d)) if d[i] > 0.09 and (i + 1) > 0] + [n]
# merge cuts closer than 3 frames
clean = [0]
for c in cuts[1:]:
    if c - clean[-1] >= 3 or c == n:
        clean.append(c)
cuts = clean

out = HERE / "frames"
out.mkdir(exist_ok=True)
for a, b in zip(cuts[:-1], cuts[1:]):
    rows = lum[a:b].mean(axis=(0, 2))
    keep = np.where(rows > 0.05)[0]
    y0, y1 = (int(keep[0]), int(keep[-1]) + 1) if len(keep) else (0, H)
    if y1 - y0 > H - 40: y0, y1 = 0, H           # not letterboxed
    seg = lum[a:b, y0:y1]
    lo, hi = np.percentile(seg[:, ::4, ::4], [0.8, 99.4])
    for i in range(a, b):
        x = np.clip((lum[i, y0:y1] - lo) / max(hi - lo, 1e-3), 0, 1)
        s = 0.32
        g = np.clip(x + s * (x - 0.5) * (1 - np.abs(2 * x - 1)) * 2, 0, 1)
        rgb = INK + (PAPER - INK) * g[..., None]
        Image.fromarray(rgb.astype(np.uint8)).save(out / f"f{i:04d}.jpg", quality=90)

# shot 15 is replaced by the user's own photo (photos/shot15.jpg): graded the same way,
# a slow push-in so it is not static, and the same caption line as the footage
from PIL import ImageOps
REPL = {14: HERE / "photos/shot15.jpg"}
for k, ph in REPL.items():
    a, b = cuts[k], cuts[k + 1]
    im = ImageOps.exif_transpose(Image.open(ph)).convert("RGB")
    pw = 760; im = im.resize((pw, round(im.height * pw / im.width)), Image.LANCZOS)
    L = np.asarray(im.convert("RGB")).astype(np.float32) / 255 @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    lo, hi = np.percentile(L[::2, ::2], [0.8, 99.4])
    for j, i in enumerate(range(a, b)):
        z = 1 + 0.06 * j / max(1, b - a - 1)
        cw, ch = round(im.width / z), round(im.height / z)
        x0, y0 = (im.width - cw) // 2, round((im.height - ch) * 0.4)
        fr_i = im.crop((x0, y0, x0 + cw, y0 + ch)).resize((im.width, im.height), Image.LANCZOS)
        d = ImageDraw.Draw(fr_i)
        tw = fnt.getlength(NEW); x, y = (fr_i.width - tw) / 2, fr_i.height * 0.36
        d.text((x + 1, y + 2), NEW, font=fnt, fill=(40, 40, 40)); d.text((x, y), NEW, font=fnt, fill=(250, 250, 250))
        lum_i = np.asarray(fr_i).astype(np.float32) / 255 @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        x_ = np.clip((lum_i - lo) / max(hi - lo, 1e-3), 0, 1)
        g = np.clip(x_ + 0.32 * (x_ - 0.5) * (1 - np.abs(2 * x_ - 1)) * 2, 0, 1)
        Image.fromarray((INK + (PAPER - INK) * g[..., None]).astype(np.uint8)).save(out / f"f{i:04d}.jpg", quality=90)

shots = [{"a": a, "b": b, "t0": a / 24, "t1": b / 24} for a, b in zip(cuts[:-1], cuts[1:])]
json.dump({"frames": n, "fps": 24, "shots": shots}, open(HERE / "shots.json", "w"), indent=1)
print(n, "frames,", len(shots), "shots:", [round(s["t0"], 3) for s in shots])
