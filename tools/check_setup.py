"""Checks that each key and token works. Logs are public, so it prints PASS/FAIL only:
no secret values, no account names, no IDs and no API error bodies."""
import json, os, sys, urllib.parse, urllib.request

def call(url, token=None, data=None):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode() if data else None,
                                 headers={"User-Agent": "yt-factory/1.0 (+https://github.com/mshirazshafqat/yt-factory)"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    return json.load(urllib.request.urlopen(req, timeout=30))

def access_token(name):
    return call("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["GOOGLE_CLIENT_ID"], "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "refresh_token": os.environ[name], "grant_type": "refresh_token"})["access_token"]

failed = False
def check(label, fn):
    global failed
    try:
        ok = bool(fn())
    except Exception as e:
        ok = False
        label += f" ({type(e).__name__} {getattr(e, 'code', '')})"
    failed |= not ok
    print(("PASS  " if ok else "FAIL  ") + label)

tok = {}
check("Workspace token refreshes", lambda: tok.setdefault("ws", access_token("GOOGLE_REFRESH_TOKEN_WORKSPACE")))
check("Drive API answers", lambda: "user" in call("https://www.googleapis.com/drive/v3/about?fields=user", tok.get("ws")))
check("Calendar API answers", lambda: "items" in call("https://www.googleapis.com/calendar/v3/users/me/calendarList", tok.get("ws")))
check("Terra Drift YouTube token refreshes", lambda: tok.setdefault("yt", access_token("YT_REFRESH_TOKEN_TERRA")))
check("YouTube Data API returns a channel", lambda: len(call("https://www.googleapis.com/youtube/v3/channels?part=id&mine=true", tok.get("yt")).get("items", [])) == 1)
check("YouTube Analytics API answers", lambda: "columnHeaders" in call("https://youtubeanalytics.googleapis.com/v2/reports?ids=channel==MINE&startDate=2026-12-01&endDate=2026-12-27&metrics=views", tok.get("yt")))
check("Pixabay API returns videos", lambda: call("https://pixabay.com/api/videos/?q=waterfall&per_page=3&key=" + os.environ["PIXABAY_API_KEY"])["totalHits"] > 0)
check("Pixabay images API answers", lambda: "totalHits" in call("https://pixabay.com/api/?q=forest&per_page=3&key=" + os.environ["PIXABAY_API_KEY"]))
check("NASA library returns videos", lambda: call("https://images-api.nasa.gov/search?q=iss&media_type=video")["collection"]["metadata"]["total_hits"] > 0)
sys.exit(1 if failed else 0)
