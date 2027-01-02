"""Shared helpers. Logs are public: never print tokens, IDs, emails, names or API bodies."""
import http.client
import json, os, re, time, urllib.parse, urllib.request, urllib.error

UA = {"User-Agent": "yt-factory/1.0 (+https://github.com/mshirazshafqat/yt-factory)"}
CAL = "https://www.googleapis.com/calendar/v3"
DRIVE = "https://www.googleapis.com/drive/v3"
UPLOAD = "https://www.googleapis.com/upload/drive/v3"
CHANNEL_TOKEN = {"terra": "YT_REFRESH_TOKEN_TERRA", "ordinary": "YT_REFRESH_TOKEN_ORDINARY", "machine": "YT_REFRESH_TOKEN_MACHINE", "relax": "YT_REFRESH_TOKEN_RELAX"}
SPEC_MARK = "---spec---"


class ApiError(Exception):
    """Carries only the HTTP code and Google's short reason word, safe to print."""


def log(msg):
    print(msg, flush=True)


_tokens = {}
def token(env_name):
    t = _tokens.get(env_name)
    if t and t[1] > time.time() + 120:
        return t[0]
    data = urllib.parse.urlencode({"client_id": os.environ["GOOGLE_CLIENT_ID"], "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
                                   "refresh_token": os.environ[env_name], "grant_type": "refresh_token"}).encode()
    r = json.load(urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=data, headers=dict(UA)), timeout=30))
    _tokens[env_name] = (r["access_token"], time.time() + r.get("expires_in", 3600))
    return r["access_token"]


def _refresh_for(tok):
    """The env name whose cached token is `tok`, refreshed; None if `tok` is not one of ours."""
    for name, (t, _) in list(_tokens.items()):
        if t == tok:
            _tokens.pop(name, None)
            try:
                return token(name)
            except Exception:
                return None
    return None


def ws():
    return token("GOOGLE_REFRESH_TOKEN_WORKSPACE")


def api(method, url, tok, body=None, params=None, ctype="application/json", raw=False, timeout=120):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode()
    r = urllib.request.Request(url, data=body, method=method, headers=dict(UA))
    if tok:
        r.add_header("Authorization", f"Bearer {tok}")
    if body is not None:
        r.add_header("Content-Type", ctype)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(r, timeout=timeout) as resp:
                data = resp.read()
                return data if raw else (json.loads(data) if data else {})
        except urllib.error.HTTPError as e:
            reason = "unknown"
            try:
                reason = json.loads(e.read()).get("error", {}).get("errors", [{}])[0].get("reason", "unknown")
            except Exception:
                pass
            if e.code == 401 and tok and attempt < 3:
                # A cached access token can be refused early: get a fresh one and try again (fix 2 Jan 2027).
                fresh = _refresh_for(tok)
                if fresh:
                    tok = fresh; r.add_header("Authorization", f"Bearer {tok}")
                    time.sleep(2); continue
            if e.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(5 * (attempt + 1)); continue
            raise ApiError(f"HTTP {e.code} ({reason})")
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException, OSError):
            # URLError, read timeouts and dropped connections ("Remote end closed connection") all retry.
            if attempt < 3:
                time.sleep(5 * (attempt + 1)); continue
            raise ApiError("network error")


def get(url, timeout=120):
    """Plain download for public files (Pixabay, Commons, NASA)."""
    r = urllib.request.Request(url, headers=dict(UA))
    for attempt in range(3):
        try:
            with urllib.request.urlopen(r, timeout=timeout) as resp:
                return resp.read()
        except (urllib.error.HTTPError, urllib.error.URLError):
            if attempt == 2:
                raise ApiError("download failed")
            time.sleep(4 * (attempt + 1))


def download(url, path):
    with open(path, "wb") as f:
        f.write(get(url, timeout=600))
    return path


# ---------- Drive ----------
def drive_find(name, parent, mime=None):
    q = f"name = '{name}' and '{parent}' in parents and trashed = false"
    if mime:
        q += f" and mimeType = '{mime}'"
    res = api("GET", f"{DRIVE}/files", ws(), params={"q": q, "fields": "files(id,name)"})["files"]
    return res[0]["id"] if res else None


def drive_folder(name, parent):
    fid = drive_find(name, parent, "application/vnd.google-apps.folder")
    if fid:
        return fid
    return api("POST", f"{DRIVE}/files", ws(), {"name": name, "mimeType": "application/vnd.google-apps.folder", "parents": [parent]})["id"]


def drive_put_small(name, parent, content, mime="text/plain"):
    if isinstance(content, str):
        content = content.encode()
    existing = drive_find(name, parent)
    b = "ytf-b"
    meta = {"name": name, "mimeType": mime}
    if not existing:
        meta["parents"] = [parent]
    body = (f"--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n--{b}\r\nContent-Type: {mime}\r\n\r\n").encode() + content + f"\r\n--{b}--".encode()
    url = f"{UPLOAD}/files/{existing}" if existing else f"{UPLOAD}/files"
    return api("PATCH" if existing else "POST", url + "?uploadType=multipart", ws(), body, ctype=f"multipart/related; boundary={b}")["id"]


def drive_put_big(path, name, parent, mime):
    """Resumable upload for videos."""
    size = os.path.getsize(path)
    existing = drive_find(name, parent)
    meta = {"name": name}
    if not existing:
        meta["parents"] = [parent]
    url = (f"{UPLOAD}/files/{existing}" if existing else f"{UPLOAD}/files") + "?uploadType=resumable"
    r = urllib.request.Request(url, data=json.dumps(meta).encode(), method="PATCH" if existing else "POST", headers=dict(UA))
    r.add_header("Authorization", f"Bearer {ws()}"); r.add_header("Content-Type", "application/json; charset=UTF-8")
    r.add_header("X-Upload-Content-Type", mime); r.add_header("X-Upload-Content-Length", str(size))
    session = urllib.request.urlopen(r, timeout=60).headers["Location"]
    chunk = 32 * 1024 * 1024
    with open(path, "rb") as f:
        pos = 0
        while pos < size:
            data = f.read(chunk)
            end = pos + len(data) - 1
            q = urllib.request.Request(session, data=data, method="PUT", headers=dict(UA))
            q.add_header("Content-Range", f"bytes {pos}-{end}/{size}")
            try:
                resp = urllib.request.urlopen(q, timeout=600)
                return json.loads(resp.read())["id"]
            except urllib.error.HTTPError as e:
                if e.code != 308:
                    raise ApiError(f"HTTP {e.code} (upload)")
            pos = end + 1
    raise ApiError("upload ended early")


def drive_download(file_id, path):
    data = api("GET", f"{DRIVE}/files/{file_id}?alt=media", ws(), raw=True, timeout=900)
    with open(path, "wb") as f:
        f.write(data)
    return path


def config():
    """factory-config.json lives in Drive, never in the repo."""
    root = api("GET", f"{DRIVE}/files", ws(), params={"q": "name = 'YT Factory' and 'root' in parents and trashed = false", "fields": "files(id)"})["files"][0]["id"]
    planning = drive_find("00 Planning", root)
    cfg_id = drive_find("factory-config.json", planning)
    return json.loads(api("GET", f"{DRIVE}/files/{cfg_id}?alt=media", ws(), raw=True))


# ---------- Calendar ----------
def events(cal, start_iso, end_iso):
    out, page = [], None
    while True:
        p = {"timeMin": start_iso, "timeMax": end_iso, "singleEvents": "true", "orderBy": "startTime", "maxResults": 250}
        if page:
            p["pageToken"] = page
        r = api("GET", f"{CAL}/calendars/{urllib.parse.quote(cal)}/events", ws(), params=p)
        out += r.get("items", [])
        page = r.get("nextPageToken")
        if not page:
            return out


def patch_event(cal, ev_id, **fields):
    return api("PATCH", f"{CAL}/calendars/{urllib.parse.quote(cal)}/events/{ev_id}", ws(), fields)


def state(ev):
    # Case-insensitive, so "Approved" or "approved" counts the same as "APPROVED".
    m = re.match(r"\s*([A-Za-z]+)\b", ev.get("summary", ""))
    return m.group(1).upper() if m else ""


def set_state(cal, ev, new, extra_desc=None):
    """Title format: STATE [progress] | Channel | Title. Everything before the first ' | ' is replaced."""
    summ = ev.get("summary", "")
    rest = summ.split(" | ", 1)[1] if " | " in summ else re.sub(r"^\s*[A-Za-z]+\s*", "", summ)
    fields = {"summary": f"{new} | {rest}"}
    if extra_desc is not None:
        fields["description"] = extra_desc
    return patch_event(cal, ev["id"], **fields)


def spec(ev):
    d = ev.get("description", "") or ""
    if SPEC_MARK not in d:
        return None
    raw = d.split(SPEC_MARK, 1)[1]
    raw = re.sub(r"<[^>]+>", "", raw).replace("&quot;", '"').replace("&amp;", "&").replace("&nbsp;", " ")
    try:
        return json.loads(raw.strip())
    except ValueError:
        # A cut-off spec (calendar notes hold at most 8,192 characters) must not stop an upload:
        # the upload itself reads metadata.json from Drive. Keep the fields we can still read.
        out = {"_broken": True}
        for k in ("channel", "slug", "title", "keyword", "event_id"):
            m = re.search(r'"%s"\s*:\s*"([^"]*)"' % k, raw)
            if m:
                out[k] = m.group(1)
        return out


# Build-only fields: the job folder keeps them; the calendar notes do not need them.
# (Terra footage and sound fields stay: GitHub needs them to produce a video again after CHECK.)
SPEC_BUILD_ONLY = ("labels", "shots", "words", "frames", "accents", "glow", "licences_csv")
SPEC_MAX_CHARS = 5000


def pack_spec(sp):
    """The spec block written into calendar notes: small enough to never be cut off."""
    slim = {k: v for k, v in sp.items() if k not in SPEC_BUILD_ONLY}
    txt = json.dumps(slim, indent=1)
    if len(txt) > SPEC_MAX_CHARS:
        txt = json.dumps(slim, separators=(",", ":"))
    if len(txt) > SPEC_MAX_CHARS:
        slim = {k: slim[k] for k in ("channel", "slug", "event_id", "title", "keyword", "category", "hashtags", "tags") if k in slim}
        txt = json.dumps(slim, separators=(",", ":"))
    return SPEC_MARK + "\n" + txt


def human_part(ev):
    return (ev.get("description", "") or "").split(SPEC_MARK, 1)[0].rstrip()


# Minimum time between two uploads on the same channel, for videos whose render ran late.
UPLOAD_GAP_H = {"terra": 20, "ordinary": 3, "machine": 3, "relax": 3}


def approve_after_render(cal, ev, channel, extra_desc=None):
    """Marks a finished video APPROVED. Shiraz, 29 Dec: render ahead and bank videos, each
    channel keeps its planned cadence. So the upload time is the latest of: the event's
    planned slot, 10 minutes from now, and UPLOAD_GAP_H after that channel's previous upload."""
    import datetime as _dt
    now = _dt.datetime.now(_dt.timezone.utc)
    gap = _dt.timedelta(hours=UPLOAD_GAP_H.get(channel, 3))
    latest = None
    for e in events(cal, (now - gap).isoformat(), (now + _dt.timedelta(days=30)).isoformat()):
        if e["id"] == ev["id"] or state(e) not in ("APPROVED", "UPLOADING", "POSTED"):
            continue
        if ((spec(e) or {}).get("channel")) != channel:
            continue
        t = _dt.datetime.fromisoformat(e["start"]["dateTime"].replace("Z", "+00:00"))
        if t > max(now, _dt.datetime.fromisoformat(ev["start"]["dateTime"].replace("Z", "+00:00"))):
            continue   # a banked video planned later does not push this one back
        latest = t if latest is None or t > latest else latest
    planned = _dt.datetime.fromisoformat(ev["start"]["dateTime"].replace("Z", "+00:00"))
    when = max(now + _dt.timedelta(minutes=10), planned)
    if latest and latest + gap > when:
        when = latest + gap
    when = when.replace(second=0, microsecond=0)
    st = ev["start"]["dateTime"]; en = ev["end"]["dateTime"]
    dur = _dt.datetime.fromisoformat(en.replace("Z", "+00:00")) - _dt.datetime.fromisoformat(st.replace("Z", "+00:00"))
    patch_event(cal, ev["id"], start={"dateTime": when.isoformat()}, end={"dateTime": (when + dur).isoformat()})
    set_state(cal, ev, "APPROVED", extra_desc=extra_desc)
    return when
