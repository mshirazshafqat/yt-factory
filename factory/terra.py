"""Terra Drift producer: licensed footage + layered nature sound -> 10-15 minute 1080p video.
Follows SOP 10. Logs print counts and PASS/FAIL only."""
import csv, io, json, math, os, random, re, subprocess, urllib.parse
from .common import get, download, log, ApiError

FONT = os.path.join(os.path.dirname(__file__), "..", "assets", "fonts", "space-grotesk-700.ttf")
SUNNY = {"sun", "sunny", "sunlight", "sunbeam", "sunbeams", "sunshine", "rays", "sunrise", "sunset", "golden", "dry", "summer", "blue sky", "sky"}
BANNED_TAGS = {"fantasy", "magic", "magical", "ai", "generated", "animation", "animated", "3d", "render", "cartoon", "glowing", "neon", "people", "person", "man", "woman", "girl", "boy", "child", "couple", "text", "logo", "city", "car", "traffic", "selfie", "model"}
OK_LICENCES = ("cc0", "public domain", "cc by 4.0", "cc by 3.0", "cc by 2.5", "cc by 2.0", "pd")
W, H, FPS = 1920, 1080, 30
XF = 2.5  # cross-dissolve seconds


def sh(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"command failed: {cmd[0]} (exit {r.returncode})")
    return r.stdout + r.stderr


def probe_duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    try:
        return float(out.strip())
    except ValueError:
        return 0.0


# ---------- footage ----------
def pixabay_hits(query, key):
    url = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode({"key": key, "q": query, "per_page": 50, "safesearch": "true", "order": "popular"})
    return json.loads(get(url)).get("hits", [])


def pick_footage(sp, work, key):
    seen, picked = set(), []
    exclude = BANNED_TAGS | set(sp.get("footage_exclude", []))
    require = set(sp.get("footage_require", []))
    if sp.get("weather") == "rain":
        exclude |= SUNNY
    target = sp["duration_s"]
    for q in sp["footage_queries"]:
        for h in pixabay_hits(q, key):
            tags = {t.strip().lower() for t in h.get("tags", "").split(",")}
            words = set(" ".join(tags).split())
            if h["id"] in seen or (words & exclude) or (tags & exclude) or h.get("duration", 0) < 8:
                continue
            if require and not (words & require):
                continue
            v = h["videos"].get("large") or {}
            if v.get("width", 0) < 1920 or not v.get("url"):
                continue
            seen.add(h["id"])
            picked.append({"id": h["id"], "url": v["url"], "dur": h["duration"], "user": h.get("user", ""), "page": h.get("pageURL", ""), "query": q})
    random.Random(sp["slug"]).shuffle(picked)
    # take clips until the planned runtime is covered (each shot max 40 s)
    plan, total = [], 0.0
    for c in picked:
        shot = min(c["dur"], 40)
        plan.append(dict(c, shot=shot))
        total += shot - XF
        if total >= target + 75:  # spare for clips dropped as too dark
            break
    if total < target:
        raise RuntimeError(f"not enough footage: {len(plan)} clips cover {int(total)} s of {target} s")
    log(f"INFO  footage: {len(plan)} clips from {len(seen)} candidates")
    return plan


BLACK_VF = "blackdetect=d=0.5:pix_th=0.06"   # the same settings the QC check uses
MIN_CLEAN_S = 6.0


def black_spans(path, margin=0.4):
    r = subprocess.run(["ffmpeg", "-i", path, "-vf", BLACK_VF, "-an", "-f", "null", "-"], capture_output=True, text=True).stderr
    return [(max(0.0, float(a) - margin), float(b) + margin) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r)]


def longest_clean_span(spans, dur):
    edges, t, best = sorted(spans), 0.0, (0.0, 0.0)
    for s, e in edges + [(dur, dur)]:
        if s - t > best[1] - best[0]:
            best = (t, s)
        t = max(t, e)
    return best


def normalise_clip(c, i, work, grade):
    raw = download(c["url"], os.path.join(work, f"raw{i}.mp4"))
    out = os.path.join(work, f"n{i:03d}.mp4")
    g = grade or {}
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},"
          f"eq=brightness={g.get('brightness', 0)}:saturation={g.get('saturation', 1)}:contrast={g.get('contrast', 1)},format=yuv420p")
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-t", str(c["shot"]), "-an", "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", out])
    os.remove(raw)
    c["shot"] = probe_duration(out)
    # Dark-clip filter (2 Jan 2027): the QC's own black detector runs on every clip. A clip with black
    # stretches is cut to its longest clean part; if that is too short it is dropped later (c["black"]).
    blk = black_spans(out)
    c["black"] = 0.0
    if blk:
        a, b = longest_clean_span(blk, c["shot"])
        if b - a >= MIN_CLEAN_S:
            cut = out.replace(".mp4", "c.mp4")
            sh(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{a:.2f}", "-i", out, "-t", f"{b - a:.2f}", "-an",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", cut])
            os.replace(cut, out)
            c["shot"] = probe_duration(out)
            c["black"] = sum(e - s for s, e in black_spans(out))
        else:
            c["black"] = sum(e - s for s, e in blk)
    st = subprocess.run(["ffmpeg", "-i", out, "-vf", "fps=1,signalstats,metadata=print:key=lavfi.signalstats.YAVG", "-f", "null", "-"], capture_output=True, text=True).stderr
    ys = [float(x) for x in re.findall(r"YAVG=([\d.]+)", st)]
    c["luma"] = sum(ys) / len(ys) if ys else 0
    return out


def join_with_dissolves(clips, durs, out):
    if len(clips) == 1:
        os.replace(clips[0], out); return
    inputs = sum([["-i", c] for c in clips], [])
    parts, last, offset = [], "[0:v]", 0.0
    for i in range(1, len(clips)):
        offset += durs[i - 1] - XF
        lab = f"[v{i}]"
        parts.append(f"{last}[{i}:v]xfade=transition=fade:duration={XF}:offset={offset:.3f}{lab}")
        last = lab
    sh(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(parts), "-map", last,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", out])


DESC_ANIMALS = (r"\bbirds?\b", r"birdsong", r"\bowls?\b", r"crickets?", r"\bfrogs?\b", r"insects?", r"chirp", r"cicadas?", r"wildlife")

# ---------- sound ----------
NOT_FIELD = ("podcast", "episode", "edition", "music", "song", "isrc", "album", "remix", "speech", "talk", "interview",
             "radio", "lecture", "poem", "reading", "librivox", "news", "voice", "spoken", "orchestra", "piano", "guitar",
             "synth", "composition", "kevin macleod", "soundtrack", "theme", "track ", "(ia ", "ia_", "sermon", "audiobook")
ANIMALS = ("frog", "toad", "croak", "peeper", "bird", "birdsong", "owl", "cricket", "insect", "cicada", "katydid", "dog",
           "bark", "cat ", "cow", "sheep", "goat", "rooster", "chicken", "duck", "goose", "geese", "monkey", "wolf",
           "animal", "wildlife", "bat ", "bee ", "bees", "mosquito", "whale", "seal ", "gull", "parrot", "crow", "pigeon",
           "horse", "pig ", "elephant", "lion", "chorus", "chirp", "tweet", "coyote", "loon", "heron",
           "bioacoustica", "xeno-canto", "orthoptera", "species", "taxon", "fauna", "zoolog")


def _text(em, key):
    return re.sub(r"<[^>]+>", " ", em.get(key, {}).get("value", "")).lower()


def commons_audio(query, allow_animals=False):
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 40,
              "gsrsearch": f"{query} filetype:audio", "prop": "imageinfo", "iiprop": "url|extmetadata|size"}
    data = json.loads(get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)))
    out = []
    for p in (data.get("query", {}).get("pages", {}) or {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        em = ii.get("extmetadata", {})
        lic = em.get("LicenseShortName", {}).get("value", "").lower()
        if not lic or any(x in lic for x in ("sa", "nc", "nd", "gfdl")) or not any(lic.startswith(o) for o in OK_LICENCES):
            continue
        artist = re.sub(r"<[^>]+>", "", em.get("Artist", {}).get("value", "")).strip()
        hay = " ".join([p["title"].lower().replace("_", " "), artist.lower(), _text(em, "ImageDescription"),
                        _text(em, "Categories"), _text(em, "ObjectName")]) + " "
        if any(w in hay for w in NOT_FIELD):
            continue  # talk, music and podcasts are not nature recordings
        if not allow_animals and any(w in hay for w in ANIMALS):
            continue  # calm channel: no croaks, barks or bird calls unless the layer asks for them
        title_words = set(re.findall(r"[a-z]+", p["title"].lower()))
        if not any(w in title_words or w + "s" in title_words for w in query.lower().split()):
            continue  # the file name itself must be about the sound we want
        out.append({"title": p["title"], "url": ii.get("url"), "page": ii.get("descriptionurl"), "licence": em.get("LicenseShortName", {}).get("value", ""),
                    "artist": artist or "Unknown", "size": ii.get("size", 0)})
    return sorted(out, key=lambda x: -x["size"])


def freesound_audio(query, allow_animals=False, min_s=30):
    """Freesound field recordings, CC0 or CC BY only (needs FREESOUND_API_KEY). Uses the public HQ preview."""
    key = os.environ.get("FREESOUND_API_KEY")
    if not key:
        return []
    params = {"query": query, "page_size": 50, "token": key, "sort": "rating_desc",
              "filter": f'duration:[{min_s} TO 3600] license:("Creative Commons 0" OR "Attribution")',
              "fields": "id,name,tags,description,license,username,duration,previews,url"}
    try:
        data = json.loads(get("https://freesound.org/apiv2/search/text/?" + urllib.parse.urlencode(params)))
    except Exception as e:
        log(f"INFO  freesound search failed ({type(e).__name__})")
        return []
    out = []
    for r in data.get("results", []):
        lic = (r.get("license") or "").lower()
        if "publicdomain/zero" in lic:
            name = "CC0 1.0"
        elif "/licenses/by/" in lic:
            name = "CC BY " + (re.findall(r"/by/([\d.]+)", lic) or ["4.0"])[0]
        else:
            continue
        hay = " ".join([r.get("name", ""), " ".join(r.get("tags", [])), r.get("description", "")]).lower() + " "
        if any(w in hay for w in NOT_FIELD) or (not allow_animals and any(w in hay for w in ANIMALS)):
            continue
        words = set(re.findall(r"[a-z]+", (r.get("name", "") + " " + " ".join(r.get("tags", []))).lower()))
        if not any(w in words or w + "s" in words for w in query.lower().split()):
            continue
        url = (r.get("previews") or {}).get("preview-hq-mp3")
        if url:
            out.append({"title": r["name"], "url": url, "page": r.get("url"), "licence": name,
                        "artist": r.get("username", "Unknown"), "size": int(r.get("duration", 0) * 1000), "source": "Freesound"})
    return sorted(out, key=lambda x: -x["size"])


def build_layer(layer, work, total, idx, used):
    allow = layer.get("animals", False)
    cands = freesound_audio(layer["query"], allow, layer.get("min_s", 30)) + commons_audio(layer["query"], allow)
    for cand in cands:
        if cand["url"] in used:
            continue
        src = download(cand["url"], os.path.join(work, f"snd{idx}" + os.path.splitext(cand["url"])[1]))
        d = probe_duration(src)
        if d < layer.get("min_s", 30):
            continue
        used.add(cand["url"])
        wav = os.path.join(work, f"snd{idx}.wav")
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-ac", "2", "-ar", "48000", wav])
        # loop with long crossfades so the joins cannot be heard
        xf = min(6.0, d / 4)
        copies = max(1, math.ceil((total + xf) / (d - xf)))
        if copies == 1:
            looped = wav
        else:
            inputs = sum([["-i", wav] for _ in range(copies)], [])
            parts, last = [], "[0:a]"
            for i in range(1, copies):
                parts.append(f"{last}[{i}:a]acrossfade=d={xf}:c1=qsin:c2=qsin[a{i}]"); last = f"[a{i}]"
            looped = os.path.join(work, f"loop{idx}.wav")
            sh(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(parts), "-map", last, looped])
        out = os.path.join(work, f"layer{idx}.wav")
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", looped, "-t", str(total), "-af", f"volume={layer.get('gain_db', 0)}dB", out])
        return out, cand
    raise RuntimeError(f"no licensed sound found for layer {idx}")


def mix_sound(sp, work, total):
    used, layers, credits = set(), [], []
    for i, layer in enumerate(sp["sound_layers"]):
        try:
            path, cand = build_layer(layer, work, total, i, used)
            layers.append(path); credits.append(cand)
        except RuntimeError:
            if i == 0:
                raise
            log(f"INFO  optional sound layer {i} skipped (no licensed match)")
    inputs = sum([["-i", p] for p in layers], [])
    mix = f"amix=inputs={len(layers)}:normalize=0," if len(layers) > 1 else ""
    lo, tp = sp.get("lufs", -19), sp.get("true_peak", -3)
    pre = os.path.join(work, "premix.wav")
    sh(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex",
        f"{''.join(f'[{i}:a]' for i in range(len(layers)))}{mix}afade=t=in:d=5,afade=t=out:st={total - 10}:d=10[a]",
        "-map", "[a]", "-ar", "48000", "-c:a", "pcm_f32le", pre])   # float: summed layers must not clip before mastering
    out = os.path.join(work, "sound.wav")
    master(pre, out, lo, tp)
    log(f"INFO  sound: {len(layers)} layers")
    return out, credits



def _measure(path):
    """Integrated loudness and true peak, measured on an AAC encode like the one YouTube gets."""
    enc = path + ".m4a"
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-c:a", "aac", "-b:a", "192k", enc])
    r = subprocess.run(["ffmpeg", "-i", enc, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    I = re.findall(r"I:\s+(-?[\d.]+) LUFS", r); P = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r)
    os.remove(enc)
    return float(I[-1]), float(P[-1])


def master(pre, out, lo=-19, tp=-3):
    """Loudness to `lo` LUFS with true peak under `tp` dBTP after AAC (fix 2 Jan 2027: thunder and fire
    transients went up to +2.9 dBTP because the old limiter worked on samples, not true peaks).
    Gain, then a 4x oversampled limiter; measured on the encode and corrected up to 4 times."""
    gain = 0.0
    m = subprocess.run(["ffmpeg", "-i", pre, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    gain = lo - float(re.findall(r"I:\s+(-?[\d.]+) LUFS", m)[-1])
    ceil = tp - 2.0
    for _ in range(4):
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", pre, "-af",
            f"volume={gain:.2f}dB,aresample=192000,alimiter=limit={10 ** (ceil / 20):.4f}:attack=1:release=60:level=disabled,aresample=48000",
            "-ar", "48000", out])
        I, P = _measure(out)
        if abs(I - lo) <= 0.5 and P <= tp + 0.5:
            break
        gain += lo - I
        if P > tp + 0.5:
            ceil -= (P - tp) + 0.3
    log(f"INFO  master: {I:.1f} LUFS, {P:.1f} dBTP (gain {gain:+.1f} dB, ceiling {ceil:.1f} dB)")
    return out

# ---------- finishing ----------
def finish(video, sound, sp, out):
    from . import outro
    txt = sp["overlay_text"].replace(":", r"\:").replace("'", "")
    # like-and-subscribe card over the last 22 s (lower left; the right side stays free for end-screen buttons)
    ov_dir = os.path.join(os.path.dirname(out), "outro")
    outro.frames(ov_dir, "terra", fps=24, seconds=4.0)
    st = max(0, sp["_total"] - 22)
    vf = (f"[0:v]drawtext=fontfile={FONT}:text='{txt}':fontsize=64:fontcolor=white:alpha='if(lt(t,3.5),1,max(0,1-(t-3.5)/1.5))':"
          f"x=(w-text_w)/2:y=h*0.78:shadowcolor=black@0.6:shadowx=2:shadowy=2[t];"
          f"[2:v]setpts=PTS+{st}/TB[ov];[t][ov]overlay=eof_action=repeat:enable='gte(t,{st})',"
          f"fade=t=in:d=2,fade=t=out:st={sp['_total'] - 6}:d=6[v]")
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", sound, "-framerate", "24", "-i", os.path.join(ov_dir, "ov_%04d.png"),
        "-filter_complex", vf, "-map", "[v]", "-map", "1:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", "-shortest", out])


def thumbnail(first_clip, sp, out):
    from PIL import Image, ImageDraw, ImageFont, ImageEnhance
    frame = out + ".png"
    sh(["ffmpeg", "-y", "-loglevel", "error", "-ss", "4", "-i", first_clip, "-frames:v", "1", "-vf", "scale=1280:720", frame])
    im = Image.open(frame).convert("RGB")
    im = ImageEnhance.Brightness(im).enhance(1.12); im = ImageEnhance.Contrast(im).enhance(1.08)
    d = ImageDraw.Draw(im)
    lines = sp["thumb_text"].split("\n")
    size = 150 if max(len(l) for l in lines) <= 11 else 115
    f = ImageFont.truetype(FONT, size)
    y = 720 - 60 - len(lines) * (size + 10)
    for l in lines:
        w = d.textlength(l, font=f)
        d.text(((1280 - w) / 2, y), l, font=f, fill="white", stroke_width=8, stroke_fill="black")
        y += size + 10
    im.save(out, quality=90)
    os.remove(frame)


def contact_sheet(path, total, out):
    """12 frames spread across the video, for the visual check."""
    from PIL import Image
    frames = []
    for k in range(12):
        t = 8 + (total - 20) * k / 11
        f = f"{out}.{k}.jpg"
        sh(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.1f}", "-i", path, "-frames:v", "1", "-vf", "scale=480:270", f])
        frames.append(Image.open(f))
    sheet = Image.new("RGB", (480 * 4 + 30, 270 * 3 + 20), "white")
    for k, im in enumerate(frames):
        sheet.paste(im, ((k % 4) * 490, (k // 4) * 280))
    sheet.save(out, quality=85)
    for k in range(12):
        os.remove(f"{out}.{k}.jpg")


def qc(path, sp):
    res = []
    d = probe_duration(path)
    res.append(("Duration 10:00-15:00", 600 <= d <= 900, f"{d:.0f} s"))
    v = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()
    res.append(("Resolution 1920x1080", v == "1920,1080", v))
    bd = subprocess.run(["ffmpeg", "-i", path, "-vf", "blackdetect=d=0.5:pix_th=0.06", "-an", "-f", "null", "-"], capture_output=True, text=True).stderr
    blacks = [float(x) for x in re.findall(r"black_start:([\d.]+)", bd)]
    blacks = [b for b in blacks if 1.0 < b < d - 12]  # ignore planned fades
    res.append(("No black gaps", not blacks, f"{len(blacks)} found"))
    lo = subprocess.run(["ffmpeg", "-i", path, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    I = re.findall(r"I:\s+(-?[\d.]+) LUFS", lo); P = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", lo)
    I = float(I[-1]) if I else 0.0; P = float(P[-1]) if P else 0.0
    res.append(("Loudness -20 to -18 LUFS", -20.5 <= I <= -17.5, f"{I:.1f} LUFS"))
    res.append(("True peak at or below -2 dBTP", P <= -2.0, f"{P:.1f} dBTP"))
    title = sp["title"]
    res.append(("Title keyword first, max 60 chars", title.lower().startswith(sp["keyword"].lower()) and len(title) <= 60, f"{len(title)} chars"))
    res.append(("1-3 hashtags", 1 <= len(sp["hashtags"]) <= 3, str(len(sp["hashtags"]))))
    res.append(("Description starts with keyword", sp["description"][0].lower().startswith(sp["keyword"].lower()), ""))
    bad = sorted({w for w in DESC_ANIMALS if re.search(w, re.sub(r"\bno birds?\b", "", " ".join(sp["description"]), flags=re.I), re.I)})   # Shiraz: as few animal sounds as possible
    res.append(("Description names no animals", not bad, ", ".join(bad)))
    return res


def description_text(sp, footage, sounds):
    lines = list(sp["description"]) + [""]
    lines.append("Footage: Pixabay (" + ", ".join(sorted({c['user'] for c in footage if c['user']})[:12]) + ").")
    for s in sounds:
        lines.append(f"Sound: {s['title'].replace('File:', '')} by {s['artist']}, {s['licence']}, via {s.get('source', 'Wikimedia Commons')}.")
    lines += ["", "Made with 3D software and AI tools.", "", " ".join(sp["hashtags"])]
    return "\n\n".join(l for l in lines if l is not None).replace("\n\n\n\n", "\n\n")


def licences_csv(footage, sounds):
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["type", "source", "url", "creator", "licence"])
    for c in footage:
        w.writerow(["video", "Pixabay", c["page"], c["user"], "Pixabay Content License"])
    for s in sounds:
        w.writerow(["audio", s.get("source", "Wikimedia Commons"), s["page"], s["artist"], s["licence"]])
    return buf.getvalue()


def produce(sp, work):
    key = os.environ["PIXABAY_API_KEY"]
    plan = pick_footage(sp, work, key)
    clips = [normalise_clip(c, i, work, sp.get("grade")) for i, c in enumerate(plan)]
    min_luma = sp.get("min_luma", 28)  # storms and night scenes are dark by nature, so their specs set it lower
    keep = [(cl, c) for cl, c in zip(clips, plan) if c["luma"] >= min_luma and c.get("black", 0) == 0]  # no dark or black-gap clips
    if len(keep) < len(plan):
        log(f"INFO  dropped {len(plan) - len(keep)} dark clip(s)")
    if len(keep) < 6:
        raise RuntimeError(f"only {len(keep)} usable clips")
    total = sum(c["shot"] for _, c in keep) - XF * (len(keep) - 1)
    reuse = 0
    while total < sp["duration_s"]:  # short on footage: show the best clips again rather than fail
        cl, c = keep[reuse % len(keep)]
        keep.append((cl, c))
        total += c["shot"] - XF
        reuse += 1
    if reuse:
        log(f"INFO  reused {reuse} clip(s) to reach {int(total)} s")
    clips, plan = [k[0] for k in keep], [k[1] for k in keep]
    durs = [c["shot"] for c in plan]
    total = sum(durs) - XF * (len(durs) - 1)
    total = min(total, sp["duration_s"] + 30)
    sp["_total"] = total
    import time as _t
    t0 = _t.time()
    joined = os.path.join(work, "joined.mp4")
    join_with_dissolves(clips, durs, joined)
    log(f"INFO  joined {len(clips)} clips in {int(_t.time() - t0)} s")
    t0 = _t.time()
    sound, sounds = mix_sound(sp, work, total)
    log(f"INFO  sound mixed in {int(_t.time() - t0)} s")
    final = os.path.join(work, "final.mp4")
    t0 = _t.time()
    finish(joined, sound, sp, final)
    log(f"INFO  final encode in {int(_t.time() - t0)} s")
    thumb = os.path.join(work, "thumb.jpg")
    thumbnail(clips[0], sp, thumb)
    sheet = os.path.join(work, "contact-sheet.jpg")
    contact_sheet(final, total, sheet)
    results = qc(final, sp)
    return {"video": final, "thumb": thumb, "sheet": sheet, "qc": results,
            "description": description_text(sp, plan, sounds), "licences": licences_csv(plan, sounds)}
