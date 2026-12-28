"""Put a trending topic into a channel's next free slot and push that channel's later PLANNED posts back.
Usage: env/bin/python worker/reshuffle.py <channel> <YYYY-MM-DD> "<title>" "<keyword>" ["<why it is trending>"]
channel: ordinary | machine | terra. The new post takes the first slot on or after the date that is still PLANNED;
that post and every later PLANNED post of the same channel move to the next slot (same time, next day per slot
pattern). READY, APPROVED and POSTED posts never move."""
import datetime as dt
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "worker"))
sys.path.insert(0, BASE)
from clock import google_env  # noqa: E402

NAMES = {"ordinary": "Ordinary, Explained", "machine": "Inside the Machine", "terra": "Terra Drift"}


def main(channel, day, title, keyword, why=""):
    google_env()
    from factory import common as C
    cal = C.config()["calendar"]
    start = dt.datetime.fromisoformat(day + "T00:00:00+05:00")
    evs = C.events(cal, start.isoformat(), (start + dt.timedelta(days=40)).isoformat())
    mine = sorted([e for e in evs if f"| {NAMES[channel]} |" in e.get("summary", "")], key=lambda e: e["start"]["dateTime"])
    planned = [e for e in mine if C.state(e) == "PLANNED"]
    if not planned:
        print("NO_PLANNED_SLOT"); return
    slots = [e["start"]["dateTime"] for e in planned]
    # move from the last one backwards so no two posts share a slot; the last post gets a new slot one day later
    last = dt.datetime.fromisoformat(slots[-1]) + dt.timedelta(days=1)
    new_starts = slots[1:] + [last.isoformat()]
    for e, ns in reversed(list(zip(planned, new_starts))):
        s = dt.datetime.fromisoformat(ns)
        C.patch_event(cal, e["id"], start={"dateTime": s.isoformat(), "timeZone": "Asia/Karachi"},
                      end={"dateTime": (s + dt.timedelta(minutes=15)).isoformat(), "timeZone": "Asia/Karachi"})
    s = dt.datetime.fromisoformat(slots[0])
    plan = {"channel": channel, "keyword": keyword, "title": title, "trending": why}
    desc = (f"{NAMES[channel]} post. TRENDING: {why}\nKeyword: {keyword}. Added by the trend scan; later planned posts moved back one slot.\n\n"
            f"---plan---\n{json.dumps(plan)}")
    C.api("POST", f"{C.CAL}/calendars/{C.urllib.parse.quote(cal)}/events", C.ws(), {
        "summary": f"PLANNED | {NAMES[channel]} | {title}", "description": desc,
        "start": {"dateTime": s.isoformat(), "timeZone": "Asia/Karachi"},
        "end": {"dateTime": (s + dt.timedelta(minutes=15)).isoformat(), "timeZone": "Asia/Karachi"}})
    print(f"RESHUFFLED {channel}: new post at {s:%Y-%m-%d %H:%M}, {len(planned)} planned post(s) moved back one slot")


if __name__ == "__main__":
    main(*sys.argv[1:6])
