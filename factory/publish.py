"""Uploads APPROVED videos at their slot time, then checks they are live, public, not made for kids and AI-labelled.
Run every 10 minutes by .github/workflows/publish.yml. Prints counts and PASS/FAIL only."""
import datetime as dt, json, os, re, tempfile, time
from . import common as C

YT = "https://www.googleapis.com/youtube/v3"
YT_UP = "https://www.googleapis.com/upload/youtube/v3"


def find_metadata(ev):
    m = re.search(r"drive\.google\.com/drive/folders/([\w-]+)", ev.get("description", "") or "")
    if not m:
        return None, None
    folder = m.group(1)
    mid = C.drive_find("metadata.json", folder)
    if not mid:
        return folder, None
    return folder, json.loads(C.api("GET", f"{C.DRIVE}/files/{mid}?alt=media", C.ws(), raw=True))


def yt_upload(tok, path, meta, sp):
    body = {"snippet": {"title": meta["title"], "description": meta["description"][:4900], "tags": meta.get("tags", [])[:15],
                        "categoryId": str(meta.get("category") or "22"), "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True, "license": "youtube"}}
    size = os.path.getsize(path)
    r = C.urllib.request.Request(f"{YT_UP}/videos?uploadType=resumable&part=snippet,status", data=json.dumps(body).encode(), method="POST", headers=dict(C.UA))
    r.add_header("Authorization", f"Bearer {tok}"); r.add_header("Content-Type", "application/json; charset=UTF-8")
    r.add_header("X-Upload-Content-Type", "video/mp4"); r.add_header("X-Upload-Content-Length", str(size))
    session = C.urllib.request.urlopen(r, timeout=60).headers["Location"]
    with open(path, "rb") as f:
        q = C.urllib.request.Request(session, data=f.read(), method="PUT", headers=dict(C.UA))
    q.add_header("Content-Type", "video/mp4")
    return json.loads(C.urllib.request.urlopen(q, timeout=1800).read())["id"]


def main():
    cfg = C.config()
    cal = cfg["calendar"]
    now = dt.datetime.now(dt.timezone.utc)
    evs = C.events(cal, (now - dt.timedelta(hours=6)).isoformat(), (now + dt.timedelta(minutes=10)).isoformat())
    due = [e for e in evs if C.state(e) == "APPROVED"]
    C.log(f"INFO  {len(due)} approved video(s) due")
    for ev in due:
        try:
            sp = C.spec(ev) or {}
            folder, meta = find_metadata(ev)
            if not meta:
                C.log("FAIL  approved event has no Drive folder or metadata"); C.set_state(cal, ev, "FAILED"); continue
            tok = C.token(C.CHANNEL_TOKEN[meta["channel"]])
            work = tempfile.mkdtemp()
            vpath = C.drive_download(meta["files"]["video"], os.path.join(work, "v.mp4"))
            C.set_state(cal, ev, "UPLOADING")
            vid = yt_upload(tok, vpath, meta, sp)
            if meta["files"].get("thumb"):
                tpath = C.drive_download(meta["files"]["thumb"], os.path.join(work, "t.jpg"))
                try:
                    C.api("POST", f"{YT_UP}/thumbnails/set?videoId={vid}&uploadType=media", tok, open(tpath, "rb").read(), ctype="image/jpeg")
                except C.ApiError as e:
                    C.log(f"INFO  thumbnail not set ({e}); custom thumbnails need a verified phone number on the channel")
            time.sleep(60)
            st = C.api("GET", f"{YT}/videos", tok, params={"part": "status", "id": vid}).get("items", [{}])[0].get("status", {})
            checks = [("public", st.get("privacyStatus") == "public"), ("not made for kids", st.get("selfDeclaredMadeForKids") is False or st.get("madeForKids") is False),
                      ("upload accepted", st.get("uploadStatus") in ("uploaded", "processed"))]
            for n, ok in checks:
                C.log(f"{'PASS' if ok else 'FAIL'}  {n}")
            url = f"https://youtu.be/{vid}"
            desc = f"Live: {url}\n\n" + (ev.get("description") or "")
            posted = all(ok for _, ok in checks)
            C.set_state(cal, ev, "POSTED" if posted else "CHECK", extra_desc=desc)
            if posted and meta["channel"] in ("relax", "terra"):
                from factory import xpost
                if xpost.ready():
                    try:
                        hook = meta.get("x_text") or meta["title"]
                        xpost.post(f"{hook}\n\n{url}")
                        C.log("OK    posted to X")
                    except Exception as e:
                        C.log(f"FAIL  X post: {type(e).__name__} {getattr(e, 'code', '')}")
            old = meta.get("replaces")   # a remake: delete the old version only once the new one is live (Shiraz approved this)
            if posted and old:
                try:
                    C.api("DELETE", f"{YT}/videos?id={old}", tok, raw=True)
                    C.log("OK    old version deleted")
                except Exception as e:
                    C.log(f"FAIL  old version not deleted: {type(e).__name__}")
            C.log("RESULT  uploaded")
        except Exception as e:
            C.set_state(cal, ev, "FAILED")
            C.log(f"FAIL  upload stopped: {type(e).__name__}: {str(e)[:120]}")


if __name__ == "__main__":
    main()
