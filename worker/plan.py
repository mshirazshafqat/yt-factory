"""Add planned posts to the YT Factory calendar from a JSON file.
Usage: env/bin/python worker/plan.py plans/<file>.json
File: [{"start": "2026-12-29T20:00:00", "summary": "QUEUED | Channel | Title", "description": "...", "minutes": 15}, ...]
Times are Asia/Karachi. A post whose title (after the state) already exists in the calendar is skipped."""
import datetime as dt
import glob
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
TZ = "Asia/Karachi"


def google_env():
    c = json.load(open(sorted(glob.glob(os.path.join(BASE, "secrets", "client_secret*.json")))[0]))
    c = c.get("web") or c.get("installed")
    os.environ["GOOGLE_CLIENT_ID"], os.environ["GOOGLE_CLIENT_SECRET"] = c["client_id"], c["client_secret"]
    os.environ["GOOGLE_REFRESH_TOKEN_WORKSPACE"] = json.load(open(os.path.join(BASE, "secrets", "google-token.json")))["refresh_token"]


def main(path):
    google_env()
    from factory import common as C
    cal = C.config()["calendar"]
    items = json.load(open(path))
    now = dt.datetime.now(dt.timezone.utc)
    have = {e.get("summary", "").split(" | ", 1)[-1] for e in C.events(cal, (now - dt.timedelta(days=2)).isoformat(),
                                                                       (now + dt.timedelta(days=70)).isoformat())}
    made = []
    for it in items:
        key = it["summary"].split(" | ", 1)[-1]
        if key in have:
            print("SKIP", key)
            continue
        start = dt.datetime.fromisoformat(it["start"])
        end = start + dt.timedelta(minutes=it.get("minutes", 15))
        body = {"summary": it["summary"], "description": it["description"],
                "start": {"dateTime": start.isoformat(), "timeZone": TZ}, "end": {"dateTime": end.isoformat(), "timeZone": TZ},
                "reminders": {"useDefault": False}}
        ev = C.api("POST", f"{C.CAL}/calendars/{C.urllib.parse.quote(cal)}/events", C.ws(), body=body)
        made.append({"id": ev["id"], "start": it["start"], "summary": it["summary"]})
        print("MADE", ev["id"], it["start"], key)
    json.dump(made, open(path.replace(".json", ".made.json"), "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
