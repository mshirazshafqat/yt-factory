"""Live status for the dashboard: written to Drive "YT Factory/00 Planning/dashboard" by the Mac clock every minute.
dash-queue.json    render queue on the Mac, one row per job with stage, progress and finish estimate
dash-schedule.json every post from yesterday to 28 days ahead, with state, Drive folder and live link
dash-github.json   the latest GitHub Actions runs
dash-system.json   clock heartbeat, disk space, time of this update
(dash-channels.json, dash-videos.json and dash-daily.json come from the GitHub stats job.)"""
import datetime as dt
import glob
import json
import os
import re
import shutil
import time
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAMES = {"Ordinary, Explained": "ordinary", "Inside the Machine": "machine", "Terra Drift": "terra"}
_folder = {}


def _folder_id(C):
    if "id" not in _folder:
        root = C.api("GET", f"{C.DRIVE}/files", C.ws(), params={"q": "name = 'YT Factory' and 'root' in parents and trashed = false", "fields": "files(id)"})["files"][0]["id"]
        _folder["id"] = C.drive_folder("dashboard", C.drive_find("00 Planning", root))
    return _folder["id"]


def put(C, name, rows):
    body = json.dumps({"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "rows": rows})
    return C.drive_put_small(name, _folder_id(C), body, "text/plain")


def queue():
    rows = []
    now = time.time()
    for job in sorted(glob.glob(os.path.join(BASE, "jobs", "20*"))):
        slug = os.path.basename(job)
        try:
            sp = json.load(open(os.path.join(job, "spec.json")))
        except Exception:
            continue
        logp = os.path.join(job, "worker.log")
        log = open(logp).read() if os.path.exists(logp) else ""
        frames = sp.get("frames") or 0
        done = len(glob.glob(os.path.join(job, "frames", "f_*.jpg")))
        stage, pct, eta = "waiting", 0.0, ""
        if os.path.exists(os.path.join(job, "HOLD")):
            stage = "building scene"
        elif "WORKER_DONE" in log:
            stage, pct = "done", 100.0
            if now - os.path.getmtime(logp) > 2 * 86400:
                continue
        elif "WORKER_FAILED" in log:
            stage = "failed"
        elif "render done" in log or "assembled" in log:
            stage, pct = "editing and checks", 92.0
        elif "render start" in log:
            stage = "rendering"
            pct = round(85.0 * done / frames, 1) if frames else 0.0
            shots = sorted(glob.glob(os.path.join(job, "frames", "f_*.jpg")), key=os.path.getmtime)[-40:]
            if len(shots) > 5 and frames:
                rate = (os.path.getmtime(shots[-1]) - os.path.getmtime(shots[0])) / (len(shots) - 1)
                left = (frames - done) * rate + 240
                eta = dt.datetime.fromtimestamp(now + left, dt.timezone.utc).isoformat(timespec="minutes")
        rows.append({"job": slug, "channel": sp.get("channel", ""), "title": sp.get("title", ""), "slot": slug[:10],
                     "stage": stage, "progress": pct, "frames_done": done, "frames_total": frames,
                     "cycles_frames": sum(b - a + 1 for a, b in sp.get("cycles_ranges", [])), "eta_utc": eta,
                     "error": (re.findall(r"WORKER_FAILED (.*)", log) or [""])[-1][:160]})
    return rows


def schedule(C, cal):
    now = dt.datetime.now(dt.timezone.utc)
    evs = C.events(cal, (now - dt.timedelta(days=1)).isoformat(), (now + dt.timedelta(days=28)).isoformat())
    rows = []
    for e in evs:
        parts = [p.strip() for p in e.get("summary", "").split("|")]
        if len(parts) < 3:
            continue
        desc = e.get("description", "") or ""
        drive = re.search(r"https://drive\.google\.com/drive/folders/[\w-]+", desc)
        live = re.search(r"Live: (https://youtu\.be/[\w-]+)", desc)
        rows.append({"time_utc": e["start"].get("dateTime", ""), "state": C.state(e), "channel": parts[1], "title": parts[2],
                     "drive": drive.group(0) if drive else "", "live": live.group(1) if live else ""})
    return sorted(rows, key=lambda r: r["time_utc"])


def github():
    tok_p = os.path.join(BASE, "secrets", "github-token")
    if not os.path.exists(tok_p):
        return []
    req = urllib.request.Request("https://api.github.com/repos/mshirazshafqat/yt-factory/actions/runs?per_page=20",
                                 headers={"Authorization": "Bearer " + open(tok_p).read().strip(), "Accept": "application/vnd.github+json",
                                          "User-Agent": "yt-factory-dashboard"})
    with urllib.request.urlopen(req, timeout=30) as r:
        runs = json.loads(r.read())["workflow_runs"]
    out = []
    for x in runs:
        a, b = x.get("run_started_at") or x["created_at"], x["updated_at"]
        mins = (dt.datetime.fromisoformat(b.replace("Z", "+00:00")) - dt.datetime.fromisoformat(a.replace("Z", "+00:00"))).total_seconds() / 60
        out.append({"workflow": x["name"], "status": x["status"], "result": x.get("conclusion") or "", "started_utc": a,
                    "minutes": round(mins, 1), "link": x["html_url"]})
    return out


def system():
    beat = os.path.join(BASE, "logs", "clock.heartbeat")
    du = shutil.disk_usage(BASE)
    return [{"clock_heartbeat_utc": open(beat).read().strip() if os.path.exists(beat) else "", "disk_free_gb": round(du.free / 1e9, 1),
             "updated_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}]


def write_all(C, cal):
    ids = {}
    ids["queue"] = put(C, "dash-queue.json", queue())
    ids["schedule"] = put(C, "dash-schedule.json", schedule(C, cal))
    try:
        ids["github"] = put(C, "dash-github.json", github())
    except Exception:
        pass
    ids["system"] = put(C, "dash-system.json", system())
    return ids
