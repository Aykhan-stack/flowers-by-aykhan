#!/usr/bin/env python3
"""8D audio: the source's own soundtrack circles the listener's head.
Azimuth az(t) = 2*pi*t/ROT (same ROT as index.html, so the picture yaws with the sound).
Per sample: equal-power level difference (ILD), interaural delay up to 0.65 ms (ITD),
a low-pass that closes when the source is behind the head, and a small room.
    python3 tools/audio8d.py <source.mp4> <out.wav>
"""
import sys, subprocess
import numpy as np

SRC, OUT = sys.argv[1], sys.argv[2]
SR, ROT = 44100, 4.0
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", SRC, "-vn", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                     capture_output=True, check=True).stdout
st = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)
mono = st.mean(axis=1)
side = (st[:, 0] - st[:, 1]) * 0.5          # keep a little of the original width
n = len(mono)
t = np.arange(n) / SR
az = 2 * np.pi * t / ROT
x = np.sin(az)                               # -1 left .. +1 right
front = np.cos(az)                           # +1 front .. -1 behind

# behind-the-head darkening: one-pole low-pass whose cutoff glides 16 kHz -> 2.2 kHz
fc = 2200 + (16000 - 2200) * (0.5 + 0.5 * front)
alpha = 1 - np.exp(-2 * np.pi * fc / SR)
lp = np.empty(n); y = 0.0
for i in range(n):
    y += alpha[i] * (mono[i] - y); lp[i] = y
src = lp

def delayed(sig, d):
    """fractional per-sample delay (samples), linear interpolation"""
    idx = np.arange(n) - d
    i0 = np.clip(np.floor(idx).astype(int), 0, n - 1); i1 = np.clip(i0 + 1, 0, n - 1)
    f = idx - np.floor(idx)
    out = sig[i0] * (1 - f) + sig[i1] * f
    out[idx < 0] = 0
    return out

itd = 0.00065 * SR * x                       # samples; >0 = source on the right -> left ear late
L = delayed(src, np.maximum(itd, 0)) * np.sqrt(0.5 * (1 - x) * 0.9 + 0.05)
R = delayed(src, np.maximum(-itd, 0)) * np.sqrt(0.5 * (1 + x) * 0.9 + 0.05)
L += side * 0.25; R -= side * 0.25

# small room: a few decorrelated early reflections per ear
for d_ms, g, sgn in [(11, .22, 1), (17, .18, -1), (23, .14, 1), (31, .11, -1), (43, .08, 1), (59, .06, -1)]:
    d = int(SR * d_ms / 1000)
    L[d:] += g * (R[:-d] if sgn > 0 else L[:-d])
    R[d:] += g * (L[:-d] if sgn < 0 else R[:-d])

out = np.stack([L, R], 1)
fade = int(0.025 * SR); out[:fade] *= np.linspace(0, 1, fade)[:, None]
out[-fade:] *= np.linspace(1, 0, fade)[:, None]
out /= max(1e-9, np.abs(out).max()) / 0.89
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f64le", "-ar", str(SR), "-ac", "2", "-i", "-", OUT],
               input=out.astype(np.float64).tobytes(), check=True)
print("8D:", OUT, round(n / SR, 2), "s, one turn every", ROT, "s")
