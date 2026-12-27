"""Narration for Shorts: Kokoro text-to-speech -> narration.wav + words.json (word start/end in seconds).
Usage: env/bin/python worker/tts.py <job_dir> <voice> [speed]
Reads <job_dir>/script.txt (one beat per paragraph)."""
import json, os, sys
import numpy as np
import soundfile as sf
from kokoro import KPipeline

SR = 24000


def main(job, voice, speed=1.0):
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
