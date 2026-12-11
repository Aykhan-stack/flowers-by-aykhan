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

shots = [{"a": a, "b": b, "t0": a / 24, "t1": b / 24} for a, b in zip(cuts[:-1], cuts[1:])]
json.dump({"frames": n, "fps": 24, "shots": shots}, open(HERE / "shots.json", "w"), indent=1)
print(n, "frames,", len(shots), "shots:", [round(s["t0"], 3) for s in shots])
