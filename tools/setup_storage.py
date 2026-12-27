"""Creates the YT Factory folder tree in Drive and the YT Factory calendar.
Safe to run again: it reuses anything that already exists.
Logs are public, so it prints counts and PASS/FAIL only: no IDs, links or names of accounts."""
import json, os, sys, urllib.parse, urllib.request

UA = {"User-Agent": "yt-factory/1.0 (+https://github.com/mshirazshafqat/yt-factory)"}

def req(method, url, token, body=None, params=None):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method, headers=dict(UA))
    r.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        r.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(r, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}

def access_token():
    data = urllib.parse.urlencode({
        "client_id": os.environ["GOOGLE_CLIENT_ID"], "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_REFRESH_TOKEN_WORKSPACE"], "grant_type": "refresh_token"}).encode()
    r = urllib.request.Request("https://oauth2.googleapis.com/token", data=data, headers=dict(UA))
    return json.load(urllib.request.urlopen(r, timeout=30))["access_token"]

TOKEN = access_token()
FOLDER = "application/vnd.google-apps.folder"
created = reused = 0

def folder(name, parent=None):
    global created, reused
    q = f"name = '{name}' and mimeType = '{FOLDER}' and trashed = false"
    q += f" and '{parent}' in parents" if parent else " and 'root' in parents"
    found = req("GET", "https://www.googleapis.com/drive/v3/files", TOKEN, params={"q": q, "fields": "files(id)"})["files"]
    if found:
        reused += 1
        return found[0]["id"]
    created += 1
    body = {"name": name, "mimeType": FOLDER}
    if parent:
        body["parents"] = [parent]
    return req("POST", "https://www.googleapis.com/drive/v3/files", TOKEN, body)["id"]

CHANNELS = {
    "terra": ("10 Terra Drift", "Long videos, 1 a day, 10-15 minutes"),
    "ordinary": ("20 Ordinary, Explained", "Shorts, 2 a day, everyday science in 3D"),
    "machine": ("30 Inside the Machine", "Shorts, 2 a day, vehicles and machines in 3D"),
}

root = folder("YT Factory")
cfg = {"root": root, "planning": folder("00 Planning", root), "brand": folder("01 Brand", root),
       "channels": {}, "archive": folder("99 Archive", root)}
for key in ("research", "content calendars", "licence log", "SOPs"):
    cfg[key.replace(" ", "_")] = folder(key.capitalize() if key != "SOPs" else "SOPs", cfg["planning"])
for key, (name, _) in CHANNELS.items():
    cfg["channels"][key] = folder(name, root)
    folder(name[3:], cfg["brand"])

# Calendar
cals = req("GET", "https://www.googleapis.com/calendar/v3/users/me/calendarList", TOKEN)["items"]
cal = next((c["id"] for c in cals if c.get("summary") == "YT Factory"), None)
if cal:
    reused += 1
else:
    created += 1
    cal = req("POST", "https://www.googleapis.com/calendar/v3/calendars", TOKEN, {
        "summary": "YT Factory", "timeZone": "Asia/Karachi",
        "description": "One event per post. Each event links to its Drive folder. "
                       "Change the event title to start with APPROVED to let it upload."})["id"]
cfg["calendar"] = cal

# Save the IDs in Drive (private), not in the public repo
cfg_name = "factory-config.json"
q = f"name = '{cfg_name}' and '{cfg['planning']}' in parents and trashed = false"
existing = req("GET", "https://www.googleapis.com/drive/v3/files", TOKEN, params={"q": q, "fields": "files(id)"})["files"]
boundary = "yt-factory-boundary"
meta = {"name": cfg_name, "mimeType": "application/json"}
if not existing:
    meta["parents"] = [cfg["planning"]]
payload = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n"
           f"--{boundary}\r\nContent-Type: application/json\r\n\r\n{json.dumps(cfg, indent=2)}\r\n--{boundary}--").encode()
url = ("https://www.googleapis.com/upload/drive/v3/files/" + existing[0]["id"] if existing
       else "https://www.googleapis.com/upload/drive/v3/files") + "?uploadType=multipart"
r = urllib.request.Request(url, data=payload, method="PATCH" if existing else "POST", headers=dict(UA))
r.add_header("Authorization", f"Bearer {TOKEN}")
r.add_header("Content-Type", f"multipart/related; boundary={boundary}")
urllib.request.urlopen(r, timeout=30).read()

# Verify by reading back
ok_cfg = req("GET", "https://www.googleapis.com/drive/v3/files", TOKEN, params={"q": q, "fields": "files(id)"})["files"]
ok_cal = req("GET", f"https://www.googleapis.com/calendar/v3/calendars/{urllib.parse.quote(cal)}", TOKEN).get("summary") == "YT Factory"
print(f"Folders and calendar: {created} created, {reused} already there")
print(("PASS" if ok_cfg else "FAIL") + "  config saved in Drive")
print(("PASS" if ok_cal else "FAIL") + "  YT Factory calendar readable")
sys.exit(0 if ok_cfg and ok_cal else 1)
