"""Synthesised sound effects for formula Shorts (no downloads, no licences):
a whoosh on every cut, a soft machine hum and a rising whine. Returns a 48 kHz stereo wav."""
import numpy as np, soundfile as sf

def make(path, duration, cuts, whine=True, seed=7):
    sr = 48000; n = int(duration * sr); t = np.arange(n) / sr
    rng = np.random.default_rng(seed)
    out = np.zeros(n, np.float32)
    noise = rng.standard_normal(n).astype(np.float32)
    hum = np.convolve(noise, np.ones(400) / 400, "same") * 0.6 + 0.02 * np.sin(2 * np.pi * 55 * t)
    out += hum * 0.5
    if whine:
        f = 1800 + 1400 * np.clip(t / max(duration, 1), 0, 1)
        out += 0.012 * np.sin(2 * np.pi * np.cumsum(f) / sr)
    for c in cuts:
        w = int(0.45 * sr); s = int((c - 0.22) * sr)
        if s < 0 or s + w > n:
            continue
        env = np.sin(np.linspace(0, np.pi, w)) ** 3
        sweep = np.convolve(rng.standard_normal(w), np.ones(24) / 24, "same")
        out[s:s + w] += (sweep * env * 0.55).astype(np.float32)
    out /= max(1e-6, np.abs(out).max()); out *= 0.5
    sf.write(path, np.stack([out, out], axis=1), sr)
    return path
