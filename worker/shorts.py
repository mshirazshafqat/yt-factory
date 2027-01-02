"""Mac worker for Shorts: render (Blender, background) -> post (upscale, bloom, captions, loudness) -> QC -> Drive + calendar.
Usage:  env/bin/python worker/shorts.py run <job_dir>      (render + assemble + deliver)
        env/bin/python worker/shorts.py assemble <job_dir> (skip render)
A job dir holds: spec.json, script.txt, narration.wav, words.json, scene.blend (frames go to frames/)."""
import glob, json, math, os, re, subprocess, sys, time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "worker"))
sys.path.insert(0, BASE)
import imageio_ffmpeg
FF = imageio_ffmpeg.get_ffmpeg_exe()
BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
FONT_DIR = os.path.join(BASE, "worker", "fonts")
ACCENT = {"ordinary": "&H0000A0FF&", "machine": "&H00145AFF&", "relax": "&H00D8E640&"}  # ASS colours are BGR: yellow-orange, orange


NODE = os.path.join(BASE, "env", "node", "node-v22.12.0-darwin-arm64", "bin", "node")

def log(job, msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    open(os.path.join(job, "worker.log"), "a").write(line + "\n")


def sh(args):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{os.path.basename(args[0])} failed: {r.stderr[-400:]}")
    return r.stderr


# ---------- render ----------
def render(job):
    frames = os.path.join(job, "frames")
    os.makedirs(frames, exist_ok=True)
    for f in glob.glob(os.path.join(frames, "f_*.jpg")):  # drop half-written frames before resuming
        if os.path.getsize(f) < 2048:
            os.remove(f)
    log(job, "render start")
    t = time.time()
    # Background Blender ignores unsaved GUI prefs and falls back to CPU, so switch on the
    # Metal GPU for this run only (user prefs are never saved). Frames already on disk are kept.
    gpu = ("import bpy\n"
           "p=bpy.context.preferences.addons['cycles'].preferences\n"
           "p.compute_device_type='METAL'\n"
           "p.refresh_devices()\n"
           "[setattr(d,'use',d.type=='METAL') for d in p.devices]\n"
           "s=bpy.context.scene\n"
           "s.cycles.device='GPU'\n"
           "s.render.use_overwrite=False\n"
           "s.eevee.taa_render_samples=min(s.eevee.taa_render_samples,40)\n"
           "print('GPU_ON',[d.name for d in p.devices if d.use])")
    out = ["-o", os.path.join(frames, "f_####"), "-F", "JPEG"]
    blend = os.path.join(job, "scene.blend")
    spec = json.load(open(os.path.join(job, "spec.json")))
    if spec.get("engine") == "threejs":   # Ordinary, Explained (2 Jan 2027): three.js on the Mac GPU, same frames and labels.json
        r = subprocess.run([NODE, os.path.join(BASE, "webkit", "shotplan.mjs"), job], cwd=os.path.join(BASE, "webkit"),
                           capture_output=True, text=True, env=dict(os.environ, PATH=os.path.dirname(NODE) + ":/usr/bin:/bin"))
        if r.returncode:
            raise RuntimeError("three.js shotplan failed: " + (r.stderr or r.stdout)[-400:])
        n = len(glob.glob(os.path.join(frames, "f_*.jpg")))
        log(job, f"render done (three.js): {n} frames in {(time.time() - t) / 60:.1f} min")
        return n
    if spec.get("formula"):   # Shorts formula (29 Dec): shot plan, own cameras, tracked labels
        sh([BLENDER, "-b", blend, "--python", os.path.join(BASE, "worker", "shotplan.py"), "--", job])
        n = len(glob.glob(os.path.join(frames, "f_*.jpg")))
        log(job, f"render done: {n} frames in {(time.time() - t) / 60:.1f} min")
        return n
    # New standard (29 Dec): EEVEE for the Short, Cycles only for the frame ranges listed in
    # spec["cycles_ranges"] (water, glass, ice). Cycles ranges go first; the EEVEE pass then skips them.
    for a, b in spec.get("cycles_ranges", []):
        cyc = gpu + "\ns.render.engine='CYCLES'"
        sh([BLENDER, "-b", blend, "--python-expr", cyc] + out + ["-s", str(a), "-e", str(b), "-a"])
        log(job, f"cycles frames {a}-{b} done")
    sh([BLENDER, "-b", blend, "--python-expr", gpu] + out + ["-a"])
    n = len(glob.glob(os.path.join(frames, "f_*.jpg")))
    log(job, f"render done: {n} frames in {(time.time() - t) / 60:.1f} min")
    return n


# ---------- captions ----------
def ass_time(s):
    h, s = divmod(max(s, 0), 3600); m, s = divmod(s, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


CAPTION_POS = (540, 1740)  # bottom band of the frame, as Shiraz asked (28 Dec); centred horizontally


def captions(job, words, labels, channel, formula=False):
    acc = ACCENT.get(channel, "&H0000A0FF&")
    cap_font, cap_size, cap_out, pos = ("Inter", 92, 8, (540, 1450)) if formula else ("Space Grotesk Light", 96, 7, CAPTION_POS)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{cap_font},{cap_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,{-1 if formula else 0},0,0,0,100,100,0,0,1,{cap_out},3,5,60,170,0,1
Style: Label,Inter,54,&H00FFFFFF,&H00FFFFFF,&H00141414,&HC8141414,-1,0,0,0,100,100,0,0,3,14,0,5,60,170,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    # cards of up to 3 words, broken at punctuation
    cards, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        # break at 3 words, at punctuation, at a new beat, or at a pause (a sentence end inside a beat)
        if (len(cur) == 3 or re.search(r"[.,!?;:]$", w["w"]) or nxt is None
                or nxt.get("beat") != w.get("beat") or nxt["s"] - w["e"] > 0.12):
            cards.append(cur); cur = []
    if cur:
        cards.append(cur)
    lines = []
    for ci, card in enumerate(cards):
        card_end = cards[ci + 1][0]["s"] if ci + 1 < len(cards) else card[-1]["e"] + 0.4
        for wi, w in enumerate(card):
            end = card[wi + 1]["s"] if wi + 1 < len(card) else card_end
            txt = " ".join((f"{{\\c{acc}}}{x['w'].upper()}{{\\c&H00FFFFFF&}}" if j == wi else x["w"].upper()) for j, x in enumerate(card))
            lines.append(f"Dialogue: 0,{ass_time(w['s'])},{ass_time(end)},Cap,,0,0,0,,{{\\pos({pos[0]},{pos[1]})}}{txt}")
    for lb in labels or []:
        x, y = int(1080 * lb.get("x", 0.5)), int(1920 * lb.get("y", 0.22))
        extra = (f"\\fs{int(lb['size'])}" if lb.get("size") else "") + ("\\3a&HFF&\\4a&HFF&\\bord0" if lb.get("plain") else "")
        lines.append(f"Dialogue: 1,{ass_time(lb['start'])},{ass_time(lb['end'])},Label,,0,0,0,,{{\\pos({x},{y})\\fad(150,150){extra}}}{lb['text'].replace(chr(10), chr(92) + 'N')}")
    path = os.path.join(job, "captions.ass")
    open(path, "w").write(head + "\n".join(lines) + "\n")
    return path


# ---------- assemble ----------
def assemble(job):
    spec = json.load(open(os.path.join(job, "spec.json")))
    words = json.load(open(os.path.join(job, "words.json")))
    dur = round(words["duration"] + 0.4, 2)
    formula = bool(spec.get("formula"))
    ass = captions(job, words["words"], spec.get("labels"), spec["channel"], formula=formula)
    pre = os.path.join(job, "audio.wav")
    m = sh([FF, "-i", os.path.join(job, "narration.wav"), "-af", "loudnorm=I=-14:TP=-2:LRA=9:print_format=json", "-f", "null", "-"])
    j = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    sh([FF, "-y", "-i", os.path.join(job, "narration.wav"), "-af",
        f"loudnorm=I=-14:TP=-2:LRA=9:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,apad=pad_dur=1",
        "-ar", "48000", "-ac", "2", pre])
    music = os.path.join(job, "music.wav")
    if os.path.exists(music):   # soft music bed under the voice (Relaxation channel)
        mixed = os.path.join(job, "audio_music.wav")
        sh([FF, "-y", "-i", pre, "-i", music, "-filter_complex",
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo,volume={spec.get('music_gain', 0.22)}[m];[0:a][m]amix=inputs=2:duration=first:normalize=0",
            "-ar", "48000", "-ac", "2", mixed])
        os.replace(mixed, pre)
    if formula:   # synthesised whooshes on the cuts, soft hum and whine under the voice
        import sfx
        lab = json.load(open(os.path.join(job, "labels.json")))
        fx = sfx.make(os.path.join(job, "sfx.wav"), dur + 1, lab["cuts"], whine=spec.get("whine", True))
        mixed = os.path.join(job, "audio_sfx.wav")
        sh([FF, "-y", "-i", pre, "-i", fx, "-filter_complex",
            f"[1:a]volume={spec.get('sfx_gain', 0.3)}[f];[0:a][f]amix=inputs=2:duration=first:normalize=0",
            "-ar", "48000", "-ac", "2", mixed])
        os.replace(mixed, pre)
    # loudnorm can land 1-2 LU low on short speech; measure and trim with a plain gain + safety limiter
    meas = sh([FF, "-i", pre, "-af", "ebur128=peak=true", "-f", "null", "-"])
    I = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", meas)[-1])
    P = float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", meas)[-1])
    gain = min(-14.0 - I, -1.5 - P)
    if abs(gain) > 0.2:
        fixed = os.path.join(job, "audio_fixed.wav")
        sh([FF, "-y", "-i", pre, "-af", f"volume={gain:.2f}dB,alimiter=limit=0.84:level=false", "-ar", "48000", "-ac", "2", fixed])
        os.replace(fixed, pre)
        log(job, f"audio trim {gain:+.1f} dB (was {I:.1f} LUFS, peak {P:.1f})")
    out = os.path.join(job, "final.mp4")
    if formula:   # labels and glow drawn per frame, then a clean encode (no haze or bloom)
        import overlay
        from PIL import Image
        lab = json.load(open(os.path.join(job, "labels.json")))["frames"]
        fx_dir = os.path.join(job, "frames_fx"); os.makedirs(fx_dir, exist_ok=True)
        font = os.path.join(FONT_DIR, "inter-800.ttf")
        for fp in sorted(glob.glob(os.path.join(job, "frames", "f_*.jpg"))):
            i = int(os.path.basename(fp)[2:6])
            im = Image.open(fp).convert("RGB")
            for colour in spec.get("glow", [[25, 190, 255], [255, 110, 20]]):
                im = overlay.glow(im, tuple(colour))
            im = overlay.labels(im, lab.get(str(i), []), font)
            im.save(os.path.join(fx_dir, os.path.basename(fp)), quality=95)
        sh([FF, "-y", "-framerate", "24", "-i", os.path.join(fx_dir, "f_%04d.jpg"), "-i", pre,
            "-filter_complex", f"[0:v]format=yuv420p,subtitles={ass}:fontsdir={FONT_DIR}[v]", "-map", "[v]", "-map", "1:a",
            "-t", str(dur), "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", "24", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", out])
        log(job, f"assembled {dur:.1f}s (formula)")
        if spec.get("outro", True):
            add_outro(job, out)
        return out, spec, words
    native = spec.get("native", False)  # native 1080x1920 frames: no sharpening, lighter haze
    haze = spec.get("haze", 0.12 if native else 0.35)
    sharpen = "" if native else "unsharp=5:5:0.6,"
    fc = (f"[0:v]scale=1080:1920:flags=lanczos,{sharpen}format=gbrp,split=2[base][hl];"
          f"[hl]curves=all='0/0 0.70/0 1/1',gblur=sigma=26[bloom];"
          f"[base][bloom]blend=all_mode=screen:all_opacity={spec.get('bloom', 0.6)}[b1];"
          f"[1:v]format=gbrp,gblur=sigma=80[hz];[b1][hz]blend=all_mode=screen:all_opacity={haze},"
          f"vignette=PI/5,noise=alls=2:allf=t,format=yuv420p,subtitles={ass}:fontsdir={FONT_DIR}[v]")
    out = os.path.join(job, "final.mp4")
    sh([FF, "-y", "-framerate", "24", "-i", os.path.join(job, "frames", "f_%04d.jpg"),
        "-f", "lavfi", "-i", f"gradients=s=1080x1920:r=24:d={dur}:c0=0x26304a:c1=0x000000:x0=540:y0=0:x1=540:y1=1400:n=2:speed=0.00001",
        "-i", pre, "-filter_complex", fc, "-map", "[v]", "-map", "2:a", "-t", str(dur),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", "24", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    log(job, f"assembled {dur:.1f}s")
    if spec.get("outro", True):
        add_outro(job, out)
    return out, spec, words


OUTRO_LINE = "Thanks for watching! Like and subscribe for more."


def job_voice(job):
    reg = json.load(open(os.path.join(os.path.dirname(os.path.abspath(job)), "voice_rotation.json")))
    slug = os.path.basename(os.path.abspath(job))
    for u in reg["used"]:
        if u.split(":")[0] == slug:
            return u.split(":")[1]
    return "am_michael"


def add_outro(job, main):
    """Append the like-and-subscribe end card: last frame blurred and darkened, animated buttons, the same voice."""
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline
    from factory import outro
    voice = job_voice(job)
    pipe = KPipeline(lang_code=voice[0])
    a = np.concatenate([np.asarray(r.audio.numpy() if hasattr(r.audio, "numpy") else r.audio) for r in pipe(OUTRO_LINE, voice=voice)])
    vo = os.path.join(job, "outro_voice.wav")
    sf.write(vo, np.concatenate([np.zeros(int(24000 * 0.35), dtype=np.float32), a]), 24000)
    dur = max(3.5, round(0.35 + len(a) / 24000 + 0.5, 2))
    ov_dir = os.path.join(job, "outro")
    outro.frames(ov_dir, "short", fps=24, seconds=dur)
    last = os.path.join(job, "outro_bg.png")
    sh([FF, "-y", "-sseof", "-0.15", "-i", main, "-frames:v", "1", last])
    clip = os.path.join(job, "outro.mp4")
    sh([FF, "-y", "-loop", "1", "-framerate", "24", "-t", str(dur), "-i", last,
        "-framerate", "24", "-i", os.path.join(ov_dir, "ov_%04d.png"), "-i", vo,
        "-filter_complex", "[0:v]gblur=sigma=18,eq=brightness=-0.18:saturation=0.8,format=rgba[bg];"
                           "[bg][1:v]overlay=eof_action=repeat,format=yuv420p[v];"
                           "[2:a]loudnorm=I=-14:TP=-2,aresample=48000,aformat=channel_layouts=stereo,apad[a]",
        "-map", "[v]", "-map", "[a]", "-t", str(dur), "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", "24",
        "-c:a", "aac", "-b:a", "192k", clip])
    out = os.path.join(job, "final_outro.mp4")
    sh([FF, "-y", "-i", main, "-i", clip, "-filter_complex",
        "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a];[a]alimiter=limit=0.84:level=false[a2]",
        "-map", "[v]", "-map", "[a2]", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", "24",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    os.replace(out, main)
    log(job, f"outro added ({dur:.1f}s, voice {voice})")
    return main


def qc(job, path, spec, words):
    res = []
    info = sh([FF, "-i", path, "-vf", "blackdetect=d=0.5:pix_th=0.05", "-af", "ebur128=peak=true", "-f", "null", "-"])
    d = re.findall(r"Duration: (\d+):(\d+):([\d.]+)", info)
    dur = int(d[0][0]) * 3600 + int(d[0][1]) * 60 + float(d[0][2]) if d else 0
    lo_d, hi_d = spec.get("dur_range", [40, 90])
    res.append((f"Duration {lo_d}-{hi_d} s", lo_d <= dur <= hi_d, f"{dur:.1f} s"))
    res.append(("Resolution 1080x1920", "1080x1920" in info, ""))
    blacks = [float(x) for x in re.findall(r"black_start:([\d.]+)", info)]
    res.append(("No black gaps", not blacks, f"{len(blacks)} found"))
    I = re.findall(r"I:\s+(-?[\d.]+) LUFS", info); P = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", info)
    I = float(I[-1]) if I else 0; P = float(P[-1]) if P else 0
    res.append(("Loudness -14 LUFS (+/-1)", -15.0 <= I <= -13.0, f"{I:.1f} LUFS"))
    res.append(("True peak at or below -1 dBTP", P <= -1.0, f"{P:.1f} dBTP"))
    first = words["words"][0]["s"] if words["words"] else 9
    res.append(("Hook spoken by 0:02", first <= 2.0, f"{first:.1f} s"))
    t = spec["title"]
    res.append(("Title keyword first, max 60 chars", t.lower().startswith(spec["keyword"].lower()) and len(t) <= 60, f"{len(t)} chars"))
    res.append(("1-3 hashtags", 1 <= len(spec["hashtags"]) <= 3, str(len(spec["hashtags"]))))
    res.append(("Two sources per claim", all(len(c.get("sources", [])) >= 2 for c in spec.get("claims", [])) and bool(spec.get("claims")), f"{len(spec.get('claims', []))} claims"))
    return res, dur


def contact_sheet(job, path, dur):
    from PIL import Image
    tiles = []
    for k in range(12):
        f = os.path.join(job, f"cs{k}.jpg")
        sh([FF, "-y", "-ss", f"{0.5 + (dur - 1.5) * k / 11:.2f}", "-i", path, "-frames:v", "1", "-vf", "scale=270:480", f])
        tiles.append(Image.open(f))
    sheet = Image.new("RGB", (270 * 6 + 50, 480 * 2 + 10), "white")
    for k, im in enumerate(tiles):
        sheet.paste(im, ((k % 6) * 280, (k // 6) * 490))
    out = os.path.join(job, "contact-sheet.jpg")
    sheet.save(out, quality=85)
    for k in range(12):
        os.remove(os.path.join(job, f"cs{k}.jpg"))
    return out


def deliver(job, path, sheet, spec, results):
    import glob as g
    c = json.load(open(sorted(g.glob(os.path.join(BASE, "secrets", "client_secret*.json")))[0]))
    c = c.get("web") or c.get("installed")
    os.environ["GOOGLE_CLIENT_ID"] = c["client_id"]; os.environ["GOOGLE_CLIENT_SECRET"] = c["client_secret"]
    os.environ["GOOGLE_REFRESH_TOKEN_WORKSPACE"] = json.load(open(os.path.join(BASE, "secrets", "google-token.json")))["refresh_token"]
    sys.path.insert(0, BASE)
    from factory import common as C
    if not spec.get("description"):
        # Shorts SEO: the narration itself is the description (keyword in the first sentence)
        spec["description"] = [b.replace("\n", " ").strip() for b in open(os.path.join(job, "script.txt")).read().split("\n\n") if b.strip()]
    cfg = C.config()
    cal = cfg["calendar"]
    ev = C.api("GET", f"{C.CAL}/calendars/{C.urllib.parse.quote(cal)}/events/{spec['event_id']}", C.ws())
    start = ev["start"].get("dateTime", "")[:16].replace("T", " ").replace(":", "")
    folder = C.drive_folder(f"{start} {spec['slug']}", cfg["channels"][spec["channel"]])
    name = re.sub(r"\s+", " ", re.sub(r"[^\w\s.\-]", "", spec["title"].replace(":", " -"))).strip()
    vid = C.drive_put_big(path, f"{name}.mp4", folder, "video/mp4")
    C.drive_put_big(sheet, "contact-sheet.jpg", folder, "image/jpeg")
    desc = "\n\n".join(spec["description"] + (["Credits: " + "; ".join(spec["credits"])] if spec.get("credits") else []) + ["Sources: " + "; ".join(sorted({s for cl in spec.get("claims", []) for s in cl["sources"]}))[:1500],
                                              "Made with 3D software and AI tools.", " ".join(spec["hashtags"])])
    meta = {"title": spec["title"], "description": desc, "tags": spec.get("tags", []), "category": spec.get("category"),
            "channel": spec["channel"], "slot": ev["start"].get("dateTime"), "files": {"video": vid}}
    if spec.get("replaces"):
        meta["replaces"] = spec["replaces"]
    if spec.get("x_text"):
        meta["x_text"] = spec["x_text"]
    C.drive_put_small("metadata.json", folder, json.dumps(meta, indent=2), "application/json")
    C.drive_put_small("script.md", folder, open(os.path.join(job, "script.txt")).read(), "text/markdown")
    C.drive_put_small("sources.md", folder, "\n\n".join(f"- {cl['claim']}\n  - " + "\n  - ".join(cl["sources"]) for cl in spec.get("claims", [])), "text/markdown")
    C.drive_put_small("licences.csv", folder, spec.get("licences_csv", "type,source,url,creator,licence\n3D,built in Blender,,YT Factory,own work\n"), "text/csv")
    report = "\n".join(f"{'PASS' if ok else 'FAIL'}  {n}: {d}" for n, ok, d in results)
    C.drive_put_small("qc-report.txt", folder, report)
    failed = [r for r in results if not r[1]]
    link = f"https://drive.google.com/drive/folders/{folder}"
    head = (f"Drive folder: {link}\nQuality gate: {'all checks passed' if not failed else str(len(failed)) + ' check(s) failed, see qc-report.txt'}\n"
            f"Approved automatically after rendering; the upload time is set from when the render finished.\n\n")
    human = re.sub(r"^Drive folder:.*?\n\n", "", C.human_part(ev), flags=re.S)
    sp_public = {k: v for k, v in spec.items() if k not in ("licences_csv",)}
    # Shiraz, 29 Dec: no approval step. A video that passes the quality gate uploads as soon
    # as it is rendered; one that fails stays CHECK for a fix.
    desc = head + human + "\n\n" + C.pack_spec(sp_public)
    if failed:
        C.set_state(cal, ev, "CHECK", extra_desc=desc)
    else:
        when = C.approve_after_render(cal, ev, spec["channel"], extra_desc=desc)
        log(job, f"APPROVED, upload at {when.isoformat()}")
    return link, failed


def main(cmd, job):
    try:
        if cmd == "run":
            render(job)
        path, spec, words = assemble(job)
        results, dur = qc(job, path, spec, words)
        sheet = contact_sheet(job, path, dur)
        for n, ok, d in results:
            log(job, f"{'PASS' if ok else 'FAIL'}  {n}: {d}")
        if cmd in ("run", "assemble") and spec.get("event_id"):
            link, failed = deliver(job, path, sheet, spec, results)
            log(job, f"DELIVERED {'APPROVED' if not failed else 'CHECK'}")
        log(job, "WORKER_DONE")
    except Exception as e:
        log(job, f"WORKER_FAILED {type(e).__name__}: {str(e)[:300]}")
        raise


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
