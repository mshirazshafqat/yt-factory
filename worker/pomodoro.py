"""Pomodoro videos for Relaxation and Stress Relief (Shiraz, 29 Dec 2026).
Look: rain on a window at night, city lights in soft blur (Poly Haven CC0 HDRI), timer card on top.
Format v1: 25 min = 5 rounds of 4 min focus + 1 min break; a different 1-minute break prompt each round.
Usage: env/bin/python worker/pomodoro.py loop <loop_dir> [scale]   (render the seamless rain loop once)
       env/bin/python worker/pomodoro.py make <job_dir>            (build a video from spec.json)
       env/bin/python worker/pomodoro.py sample <job_dir> <t0> <t1> (short test cut)"""
import json, os, subprocess, sys
import numpy as np, soundfile as sf
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import imageio_ffmpeg
FF = imageio_ffmpeg.get_ffmpeg_exe()
BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
FONT = os.path.join(BASE, "worker", "fonts", "inter-800.ttf")
SR = 48000
BREAKS = ["Stand up and stretch your arms.", "Look at something far away to rest your eyes.",
          "Take three slow, deep breaths.", "Have a sip of water.", "Roll your shoulders back and relax your jaw."]

def sh(a):
    r = subprocess.run(a, capture_output=True, text=True)
    if r.returncode: raise RuntimeError(r.stderr[-600:])
    return r.stderr

def phases(rounds=5, focus=240, brk=60):
    out, t = [], 0
    for i in range(rounds):
        out.append(("FOCUS", t, t + focus, i)); t += focus
        out.append(("BREAK", t, t + brk, i)); t += brk
    return out, t

# ---------- picture ----------
def loop(loop_dir, scale=100, seconds=12, overlap=3, fps=24):
    os.makedirs(loop_dir, exist_ok=True)
    expr = (f"import bpy;S=bpy.context.scene;S.render.resolution_x=1920;S.render.resolution_y=1080;S.render.resolution_percentage={scale};"
            f"S.render.fps={fps};S.frame_start=1;S.frame_end={(seconds + overlap) * fps};S.render.image_settings.file_format='JPEG'")
    sh([BLENDER, "-b", os.path.join(BASE, "worker", "scenes", "_rain_window.blend"), "--python-expr", expr,
        "-o", os.path.join(loop_dir, "f_####"), "-a"])
    # seamless: the last `overlap` seconds crossfade into the first ones
    n = seconds * fps; o = overlap * fps
    sh([FF, "-y", "-framerate", str(fps), "-i", os.path.join(loop_dir, "f_%04d.jpg"), "-filter_complex",
        f"[0:v]split[a][b];[a]trim=start_frame={o}:end_frame={n + o},setpts=PTS-STARTPTS[main];"
        f"[b]trim=start_frame=0:end_frame={o},setpts=PTS-STARTPTS[head];"
        f"[main]split[m1][m2];[m1]trim=start_frame={n - o}:end_frame={n},setpts=PTS-STARTPTS[tail];"
        f"[m2]trim=start_frame=0:end_frame={n - o},setpts=PTS-STARTPTS[body];"
        f"[tail][head]blend=all_expr='A*(1-T/{overlap})+B*(T/{overlap})'[x];[x][body]concat=n=2:v=1[v]",
        "-map", "[v]", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", os.path.join(loop_dir, "rain_loop.mp4")])
    return os.path.join(loop_dir, "rain_loop.mp4")

def cards(job, plan, total, w=1920, h=1080, step=1):
    from PIL import Image, ImageDraw, ImageFont
    d_ = os.path.join(job, "cards"); os.makedirs(d_, exist_ok=True)
    big = ImageFont.truetype(FONT, int(h * 0.19)); lab = ImageFont.truetype(FONT, int(h * 0.043)); sub = ImageFont.truetype(FONT, int(h * 0.034))
    for s in range(0, int(total), step):
        mode, a, b, i = next(p for p in plan if p[1] <= s < p[2])
        left = b - s; frac = (s - a) / (b - a)
        col = (255, 196, 120) if mode == "FOCUS" else (140, 210, 255)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        cx, cy, bw, bh = w // 2, int(h * 0.42), int(w * 0.25), int(h * 0.21)
        d.rounded_rectangle((cx - bw, cy - bh, cx + bw, cy + bh), radius=int(h * 0.05), fill=(10, 10, 14, 125))
        top = f"{mode}  {i + 1}/5"
        tw = d.textlength(top, font=lab); d.text((cx - tw / 2, cy - bh + int(h * 0.03)), top, font=lab, fill=col + (255,))
        t = f"{left // 60:02d}:{left % 60:02d}"
        tw = d.textlength(t, font=big); d.text((cx - tw / 2, cy - int(h * 0.11)), t, font=big, fill=(255, 255, 255, 255))
        x0, x1, y = cx - int(bw * 0.8), cx + int(bw * 0.8), cy + int(bh * 0.72)
        d.rounded_rectangle((x0, y - 7, x1, y + 7), radius=7, fill=(255, 255, 255, 60))
        d.rounded_rectangle((x0, y - 7, x0 + int((x1 - x0) * frac), y + 7), radius=7, fill=col + (255,))
        if mode == "BREAK":
            msg = BREAKS[i % len(BREAKS)]; tw = d.textlength(msg, font=sub)
            d.text((cx - tw / 2, cy + bh + int(h * 0.04)), msg, font=sub, fill=(255, 255, 255, 230))
        im.save(os.path.join(d_, f"c_{s:05d}.png"))
    return d_

# ---------- sound ----------
RAIN_FILE = os.path.join(BASE, "assets", "sounds", "rain", "rain-window-2.mp3")   # CC0, Federico_Casazza, freesound 561408

def lufs(x):
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_lufs.wav"); sf.write(p, np.asarray(x, np.float32), SR)
    o = subprocess.run([FF, "-hide_banner", "-nostats", "-i", p, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    os.remove(p); import re; return float(re.search(r"I:\s+(-?[\d.]+)", o.split("Summary:")[1]).group(1))

def rain_loop(path=RAIN_FILE, xfade=8):
    """Real recording, ends trimmed, end crossfaded into the start so it tiles with no seam. Mono, -20 LUFS."""
    tmp = path + ".wav"; sh([FF, "-y", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), tmp])
    x, _ = sf.read(tmp); os.remove(tmp); x = x[2 * SR:-2 * SR]; X = xfade * SR; L = len(x) - X
    t = np.linspace(0, np.pi / 2, X); loop = x[:L].copy(); loop[:X] = x[L:L + X] * np.cos(t) + x[:X] * np.sin(t)
    return (loop * 10 ** ((-20 - lufs(loop)) / 20)).astype(np.float32)

def rain(seconds, seed=3):
    loop = rain_loop(); return loop[np.arange(int(seconds * SR)) % len(loop)]

def chime(seconds=2.2):
    t = np.arange(int(seconds * SR)) / SR; e = np.exp(-t * 2.2)
    s = sum(a * np.sin(2 * np.pi * f * t) for f, a in ((880, 0.5), (1320, 0.25), (1760, 0.12)))
    return (s * e * 0.35).astype(np.float32)

def voice(text, v="af_heart"):
    from kokoro import KPipeline
    pipe = KPipeline(lang_code=v[0])
    a = np.concatenate([np.asarray(r.audio.numpy() if hasattr(r.audio, "numpy") else r.audio) for r in pipe(text, voice=v, speed=0.92)])
    idx = np.round(np.arange(0, len(a), 24000 / SR)).astype(int); idx = idx[idx < len(a)]
    return (a[idx] * 0.8).astype(np.float32)

def audio(job, plan, total, v="af_heart"):
    bed = rain(total); vo = np.zeros_like(bed); keep = np.zeros_like(bed); ch = chime()
    def put(sig, at):
        e = min(len(bed), at + len(sig)); vo[at:e] += sig[:e - at]; keep[at:e] = 1
    for mode, a, b, i in plan:
        s = int(a * SR); put(ch, s)
        if mode == "BREAK": put(voice(f"Break. {BREAKS[i % len(BREAKS)]}", v), s + int(1.4 * SR))
        elif i > 0: put(voice("Back to focus.", v), s + int(1.4 * SR))
    vo *= 10 ** ((-13 - lufs(vo[keep > 0])) / 20)                              # voice about 7 dB over the rain
    duck = 1 - 0.35 * np.convolve(keep, np.ones(SR // 4) / (SR // 4), "same")   # rain dips about 4 dB under voice
    out = bed * duck + vo; out *= 10 ** ((-18 - lufs(out)) / 20)
    out = (np.tanh(out / 0.89) * 0.89).astype(np.float32)                        # soft limit, peaks under -1 dBFS
    p = os.path.join(job, "audio.wav"); sf.write(p, np.stack([out, out], 1), SR); return p

def build(job, t0=0, t1=None, loop_file=None, size=(1920, 1080)):
    spec = json.load(open(os.path.join(job, "spec.json"))) if os.path.exists(os.path.join(job, "spec.json")) else {}
    plan, total = phases()
    t1 = total if t1 is None else t1
    loop_file = loop_file or spec.get("loop", os.path.join(BASE, "assets", "loops", "rain_window", "rain_loop.mp4"))
    cdir = cards(job, plan, total, *size); a = audio(job, plan, total, spec.get("voice", "af_heart"))
    out = os.path.join(job, "final.mp4" if (t0, t1) == (0, total) else "sample.mp4")
    sh([FF, "-y", "-stream_loop", "-1", "-i", loop_file, "-framerate", "1", "-start_number", "0", "-i", os.path.join(cdir, "c_%05d.png"), "-i", a,
        "-filter_complex", f"[0:v]scale={size[0]}:{size[1]},fps=24[bg];[1:v]fps=24[c];[bg][c]overlay=0:0:shortest=0,trim=start={t0}:end={t1},setpts=PTS-STARTPTS,format=yuv420p[v];"
                           f"[2:a]atrim=start={t0}:end={t1},asetpts=PTS-STARTPTS[a]",
        "-map", "[v]", "-map", "[a]", "-c:v", "h264_videotoolbox", "-b:v", "8M", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    return out

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "loop": print(loop(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 100))
    elif cmd == "make": print(build(sys.argv[2]))
    elif cmd == "sample": print(build(sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), sys.argv[5] if len(sys.argv) > 5 else None, (960, 540)))
