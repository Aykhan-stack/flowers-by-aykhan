#!/usr/bin/env python3
"""Print grade for the picture source (one continuous shot, so one percentile pair for all of it):
luminance -> percentile stretch -> S-curve -> ink..paper. Writes frames/fNNNN.jpg at 30 fps, 900x1600.
    python3 tools/prep.py src/picture.mp4
"""
import sys, json, subprocess
from pathlib import Path
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent.parent
SRC = sys.argv[1]
W, H = 900, 1600
INK = np.array([0x14, 0x12, 0x10], np.float32)
PAPER = np.array([0xED, 0xE4, 0xD0], np.float32)
Y = np.array([0.2126, 0.7152, 0.0722], np.float32)

cmd = ["ffmpeg", "-v", "error", "-i", SRC, "-vf", f"fps=30,scale={W}:{H}:flags=lanczos,hqdn3d=1.5:1.5:3:3",
       "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
raw = subprocess.run(cmd, capture_output=True, check=True).stdout
n = len(raw) // (W * H * 3)
fr = np.frombuffer(raw, np.uint8).reshape(n, H, W, 3)
sample = np.stack([fr[i, ::6, ::6].astype(np.float32) / 255 @ Y for i in range(0, n, 10)])
lo, hi = np.percentile(sample, [0.8, 99.4])
out = HERE / "frames"; out.mkdir(exist_ok=True)
for i in range(n):
    x = np.clip((fr[i].astype(np.float32) / 255 @ Y - lo) / (hi - lo), 0, 1)
    g = np.clip(x + 0.32 * (x - 0.5) * (1 - np.abs(2 * x - 1)) * 2, 0, 1)
    Image.fromarray((INK + (PAPER - INK) * g[..., None]).astype(np.uint8)).save(out / f"f{i:04d}.jpg", quality=90)
json.dump({"frames": n, "fps": 30, "w": W, "h": H}, open(HERE / "frames.json", "w"))
print(n, "frames graded, percentiles", round(float(lo), 3), round(float(hi), 3))
