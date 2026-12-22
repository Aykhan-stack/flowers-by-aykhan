#!/usr/bin/env python3
"""Sad, cold grade for the karaoke clip: colour kept but muted, cool shadows, lifted blacks.
Writes frames/fNNNN.jpg at 30 fps, 900x1600.
    python3 tools/prep.py src/picture.mp4
"""
import sys, json, subprocess
from pathlib import Path
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent.parent
W, H = 900, 1600
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-vf",
                      f"fps=30,scale={W}:{H}:flags=lanczos,hqdn3d=1.5:1.5:3:3",
                      "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
n = len(raw) // (W * H * 3)
fr = np.frombuffer(raw, np.uint8).reshape(n, H, W, 3)
Y = np.array([0.2126, 0.7152, 0.0722], np.float32)
SHADOW = np.array([0.05, 0.12, 0.22], np.float32)    # cold blue-teal shadows
HIGH = np.array([1.00, 0.95, 0.88], np.float32)      # a little warmth left in the light
out = HERE / "frames"; out.mkdir(exist_ok=True)
for i in range(n):
    x = fr[i].astype(np.float32) / 255
    l = x @ Y
    x = l[..., None] + (x - l[..., None]) * 0.5                       # mute the neon
    l = np.clip(l * 0.92, 0, 1)
    tone = l[..., None]
    graded = x * 0.55 + (SHADOW * (1 - tone) + HIGH * tone) * tone * 0.45
    graded = 0.03 + graded * 0.95                                      # lifted, soft blacks
    graded = np.clip(graded, 0, 1) ** 1.18
    Image.fromarray((graded * 255).astype(np.uint8)).save(out / f"f{i:04d}.jpg", quality=90)
json.dump({"frames": n, "fps": 30, "w": W, "h": H}, open(HERE / "frames.json", "w"))
print(n, "frames graded")
