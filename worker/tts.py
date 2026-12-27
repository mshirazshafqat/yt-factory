"""Narration for Shorts: Kokoro text-to-speech -> narration.wav + words.json (word start/end in seconds).
Usage: env/bin/python worker/tts.py <job_dir> <voice|auto> [speed]
'auto' takes the next of the six voices in turn, shared by all channels (jobs/voice_rotation.json).
Reads <job_dir>/script.txt (one beat per paragraph)."""
import json, os, sys
import numpy as np
import soundfile as sf
from kokoro import KPipeline

SR = 24000


VOICES = ["am_michael", "am_adam", "af_heart", "bm_george", "bm_lewis", "bf_emma"]


def next_voice(job):
    """Rotate through all six voices across every narrated video. A job keeps its voice if re-run."""
    import json, os
    reg_p = os.path.join(os.path.dirname(os.path.abspath(job)), "voice_rotation.json")
    reg = json.load(open(reg_p)) if os.path.exists(reg_p) else {"voices": VOICES, "used": [], "next": 0}
    slug = os.path.basename(os.path.abspath(job))
    for u in reg["used"]:
        if u.split(":")[0] == slug:
            return u.split(":")[1]
    v = VOICES[reg["next"] % len(VOICES)]
    reg["used"].append(f"{slug}:{v}"); reg["next"] += 1
    json.dump(reg, open(reg_p, "w"), indent=1)
    return v


def main(job, voice, speed=1.0):
    if voice == "auto":
        voice = next_voice(job)
    print("VOICE", voice)
    text = open(os.path.join(job, "script.txt")).read().strip()
    beats = [b.strip() for b in text.split("\n\n") if b.strip()]
    pipe = KPipeline(lang_code=voice[0])  # 'a' US English, 'b' UK English
    audio, words, beat_times, t = [], [], [], 0.0
    gap = np.zeros(int(SR * 0.25), dtype=np.float32)
    for bi, beat in enumerate(beats):
        start = t
        for res in pipe(beat, voice=voice, speed=speed):
            a = res.audio.numpy() if hasattr(res.audio, "numpy") else np.asarray(res.audio)
            for tok in (res.tokens or []):
                if tok.start_ts is not None and tok.text.strip() and any(ch.isalnum() for ch in tok.text):
                    words.append({"w": tok.text, "s": round(t + tok.start_ts, 3), "e": round(t + (tok.end_ts or tok.start_ts + 0.2), 3), "beat": bi})
            audio.append(a); t += len(a) / SR
        audio.append(gap); t += len(gap) / SR
        beat_times.append({"beat": bi, "start": round(start, 3), "end": round(t, 3), "text": beat})
    wav = np.concatenate(audio)
    sf.write(os.path.join(job, "narration.wav"), wav, SR)
    json.dump({"duration": round(t, 3), "beats": beat_times, "words": words}, open(os.path.join(job, "words.json"), "w"), indent=1)
    print(f"TTS_OK {t:.1f}s {len(words)} words", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 1.0)
