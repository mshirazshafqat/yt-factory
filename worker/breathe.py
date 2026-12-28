"""Breathe-with-me Shorts for the Relaxation channel.
Usage: env/bin/python worker/breathe.py <job_dir>
spec.json needs: pattern (box | 478 | sigh | coherent), hook_spoken, hook_text, voice ("auto"), plus the usual
title/keyword/hashtags/tags/claims. Writes narration.wav and words.json (voice cues and counts at exact times),
timeline.json (phases for the scene), music.wav (a soft pad made in code, no licence needed) and the spec's labels.
Then build the scene with worker/scenes/_breathe.py and remove HOLD; the clock renders it like any Short."""
import json
import math
import os
import sys

import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tts import next_voice  # noqa: E402

SR = 24000
PATTERNS = {
    "box": {"name": "Box breathing", "phases": [("in", 4), ("hold", 4), ("out", 4), ("hold2", 4)], "rounds": 3},
    "478": {"name": "4-7-8 breathing", "phases": [("in", 4), ("hold", 7), ("out", 8)], "rounds": 2},
    "sigh": {"name": "Physiological sigh", "phases": [("in", 2), ("in2", 1), ("out", 6)], "rounds": 4},
    "coherent": {"name": "Coherent breathing", "phases": [("in", 5), ("out", 5)], "rounds": 4},
}
CUE = {"in": "Breathe in", "in2": "And in", "hold": "Hold", "hold2": "Hold", "out": "Breathe out"}
LABEL = {"in": "BREATHE IN", "in2": "ONE MORE SIP", "hold": "HOLD", "hold2": "HOLD", "out": "BREATHE OUT"}
NUM = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]


def say(pipe, voice, text, speed):
    audio, words = [], []
    t = 0.0
    for res in pipe(text, voice=voice, speed=speed):
        a = res.audio.numpy() if hasattr(res.audio, "numpy") else np.asarray(res.audio)
        for tok in (res.tokens or []):
            if tok.start_ts is not None and tok.text.strip() and any(ch.isalnum() for ch in tok.text):
                words.append({"w": tok.text, "s": t + tok.start_ts, "e": t + (tok.end_ts or tok.start_ts + 0.2)})
        audio.append(a)
        t += len(a) / SR
    return (np.concatenate(audio) if audio else np.zeros(1, np.float32)), words


def pad(seconds, sr=48000):
    """Warm ambient pad: a slow-breathing A minor add9 chord with a little air noise, stereo, quiet."""
    t = np.arange(int(seconds * sr)) / sr
    freqs = [110.0, 164.81, 220.0, 246.94, 329.63]
    L = np.zeros_like(t); R = np.zeros_like(t)
    for i, f in enumerate(freqs):
        lfo = 0.6 + 0.4 * np.sin(2 * math.pi * (0.05 + 0.013 * i) * t + i)
        L += lfo * np.sin(2 * math.pi * f * 0.999 * t + i) / (i + 1.5)
        R += lfo * np.sin(2 * math.pi * f * 1.001 * t + 2 * i) / (i + 1.5)
    noise = np.cumsum(np.random.default_rng(3).normal(0, 1, t.size))
    cs = np.concatenate([[0.0], np.cumsum(noise)]); w = 4800
    idx = np.clip(np.arange(t.size) + w // 2, 0, t.size); jdx = np.clip(np.arange(t.size) - w // 2, 0, t.size)
    noise = noise - (cs[idx] - cs[jdx]) / np.maximum(1, idx - jdx)   # soft brown "air", low end removed
    noise /= (np.abs(noise).max() + 1e-9)
    env = np.minimum(1, t / 3.0) * np.minimum(1, (seconds - t) / 3.0)
    st = np.stack([L + 0.08 * noise, R + 0.08 * noise], 1) * env[:, None]
    return (st / (np.abs(st).max() + 1e-9) * 0.5).astype(np.float32)


def main(job):
    sp = json.load(open(os.path.join(job, "spec.json")))
    pat = PATTERNS[sp["pattern"]]
    voice = sp.get("voice", "auto")
    if voice == "auto":
        voice = next_voice(job)
    from kokoro import KPipeline
    pipe = KPipeline(lang_code=voice[0])
    speed = sp.get("speed", 0.9)
    cache = {}

    def clip(text):
        if text not in cache:
            cache[text] = say(pipe, voice, text, speed)
        return cache[text]

    track, words, beats, labels, phases = [], [], [], [], []

    def place(text, at, beat, caption=True):
        a, ws = clip(text)
        track.append((at, a))
        for w in ws if caption else []:
            words.append({"w": w["w"], "s": round(at + w["s"], 3), "e": round(at + w["e"], 3), "beat": beat})
        return at + len(a) / SR

    t = place(sp["hook_spoken"], 0.15, 0)
    labels.append({"text": sp["hook_text"], "start": 0.0, "end": t + 0.3, "y": 0.15, "size": 96})
    beats.append({"beat": 0, "start": 0.0, "end": t, "text": sp["hook_spoken"]})
    t = place(sp.get("intro", "Follow the circle."), t + 0.35, 0) + 0.6
    for r in range(pat["rounds"]):
        b0 = t
        for kind, n in pat["phases"]:
            place(CUE[kind], t, r + 1)
            for k in range(2, n + 1):
                place(NUM[k - 1], t + k - 1, r + 1, caption=False)   # counts show as the big number in the orb
            labels.append({"text": LABEL[kind], "start": round(t, 2), "end": round(t + n - 0.05, 2), "y": 0.2, "size": 80, "plain": True})
            for k in range(1, n + 1):
                labels.append({"text": str(k), "start": round(t + k - 1, 2), "end": round(t + k - 0.08, 2), "y": 0.47, "size": 200, "plain": True})
            phases.append({"kind": kind, "start": round(t, 3), "end": round(t + n, 3)})
            t += n
        beats.append({"beat": r + 1, "start": round(b0, 3), "end": round(t, 3), "text": f"round {r + 1}"})
    end_line = sp.get("ending", "Now breathe normally. Notice how much calmer you feel.")
    t2 = place(end_line, t + 0.3, pat["rounds"] + 1)
    beats.append({"beat": pat["rounds"] + 1, "start": round(t, 3), "end": round(t2, 3), "text": end_line})
    dur = t2 + 0.6
    out = np.zeros(int(dur * SR) + SR, np.float32)
    for at, a in track:
        i = int(at * SR); out[i:i + len(a)] += a[: max(0, len(out) - i)]
    out = out[: int(dur * SR)]
    sf.write(os.path.join(job, "narration.wav"), out, SR)
    sf.write(os.path.join(job, "music.wav"), pad(dur + 1.0), 48000)
    json.dump({"duration": round(dur, 3), "beats": beats, "words": sorted(words, key=lambda w: w["s"])}, open(os.path.join(job, "words.json"), "w"), indent=1)
    json.dump({"pattern": sp["pattern"], "phases": phases, "duration": round(dur, 3)}, open(os.path.join(job, "timeline.json"), "w"), indent=1)
    sp["labels"] = labels
    sp["voice_used"] = voice
    if not os.path.exists(os.path.join(job, "script.txt")):
        open(os.path.join(job, "script.txt"), "w").write("\n\n".join(b["text"] for b in beats if not b["text"].startswith("round")))
    json.dump(sp, open(os.path.join(job, "spec.json"), "w"), indent=1)
    print(f"BREATHE_OK {dur:.1f}s voice={voice} phases={len(phases)}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
