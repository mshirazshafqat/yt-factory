"""One test upload through the API to see whether YouTube locks uploads from this
unverified app to private. Logs are public: prints words only, no IDs or names.
The test video is generated here with ffmpeg, uploaded as UNLISTED, read back,
then switched to PRIVATE so nobody can reach it."""
import json, os, subprocess, sys, time, urllib.parse, urllib.request

UA = {"User-Agent": "yt-factory/1.0 (+https://github.com/mshirazshafqat/yt-factory)"}

def token(name):
    data = urllib.parse.urlencode({"client_id": os.environ["GOOGLE_CLIENT_ID"], "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
                                   "refresh_token": os.environ[name], "grant_type": "refresh_token"}).encode()
    return json.load(urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=data, headers=dict(UA)), timeout=30))["access_token"]

def api(method, url, tok, body=None, ctype="application/json"):
    r = urllib.request.Request(url, data=body, method=method, headers=dict(UA))
    r.add_header("Authorization", f"Bearer {tok}")
    if body is not None:
        r.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(r, timeout=300) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            reason = json.loads(e.read()).get("error", {}).get("errors", [{}])[0].get("reason", "unknown")
        except Exception:
            reason = "unknown"
        return e.code, {"_reason": reason}

subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=6",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest", "test.mp4"], check=True)

tok = token("YT_REFRESH_TOKEN_MACHINE")
meta = {"snippet": {"title": "Upload test", "description": "Pipeline test. Not a real video.", "categoryId": "28"},
        "status": {"privacyStatus": "unlisted", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}
b = "ytf-boundary"
body = (f"--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n"
        f"--{b}\r\nContent-Type: video/mp4\r\n\r\n").encode() + open("test.mp4", "rb").read() + f"\r\n--{b}--".encode()
code, res = api("POST", "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=multipart&part=snippet,status",
                tok, body, f"multipart/related; boundary={b}")
if code >= 300:
    print(f"FAIL  upload refused (HTTP {code}, reason: {res.get('_reason')})"); sys.exit(1)
vid = res["id"]
print("PASS  upload accepted")
print(f"INFO  privacy right after upload: {res['status'].get('privacyStatus')} (asked for unlisted)")
time.sleep(45)
code, res = api("GET", f"https://www.googleapis.com/youtube/v3/videos?part=status&id={vid}", tok)
st = res.get("items", [{}])[0].get("status", {})
print(f"INFO  privacy after 45 s: {st.get('privacyStatus')}")
print(f"INFO  upload status: {st.get('uploadStatus')}")
print(f"INFO  made for kids flag: {st.get('selfDeclaredMadeForKids', st.get('madeForKids'))}")
print(f"INFO  AI (synthetic media) flag: {st.get('containsSyntheticMedia')}")
locked = st.get("privacyStatus") == "private"
print("RESULT  " + ("LOCKED to private: the app needs YouTube's API audit before public uploads" if locked
                    else "NOT locked: API uploads keep the privacy we ask for"))
# hide the test video
code, _ = api("PUT", "https://www.googleapis.com/youtube/v3/videos?part=status", tok,
              json.dumps({"id": vid, "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}}).encode())
print(("PASS" if code < 300 else "FAIL") + "  test video set to private")
