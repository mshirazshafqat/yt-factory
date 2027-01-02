"""Mac clock. Replaces GitHub's timer, which never fired for this repo.

Runs forever; start or restart it with worker/start_clock.sh. Every minute it:
  publish  - an APPROVED post is due (starts within 2 min, or started in the last 6 h):
             dispatch the publish workflow on GitHub (at most every 4 min).
  produce  - a QUEUED Terra Drift post starts within 3 days: dispatch the produce workflow
             (at most every 30 min).
  render   - no Short is rendering: start the next waiting job, earliest slot first.
             A job that died mid-render (crash, reboot) is resumed; finished frames are kept.
  beat     - writes logs/clock.heartbeat so the daily check can see it is alive.

A job is waiting when jobs/<slug>/ has spec.json, scene.blend and narration.wav, no worker.log,
and no HOLD file. GitHub dispatch needs secrets/github-token (fine-grained token, Actions
read/write on the yt-factory repo only). Without it, dispatches are skipped and logged.
"""
import datetime as dt
import glob
import json
import math
import os
import subprocess
import sys
import time
import traceback
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
JOBS = os.path.join(BASE, "jobs")
LOG = os.path.join(BASE, "logs", "clock.log")
BEAT = os.path.join(BASE, "logs", "clock.heartbeat")
PY = os.path.join(BASE, "env", "bin", "python")
REPO = "mshirazshafqat/yt-factory"
last = {"publish": 0.0, "produce": 0.0}


def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")


def google_env():
    c = json.load(open(sorted(glob.glob(os.path.join(BASE, "secrets", "client_secret*.json")))[0]))
    c = c.get("web") or c.get("installed")
    os.environ["GOOGLE_CLIENT_ID"] = c["client_id"]
    os.environ["GOOGLE_CLIENT_SECRET"] = c["client_secret"]
    os.environ["GOOGLE_REFRESH_TOKEN_WORKSPACE"] = json.load(open(os.path.join(BASE, "secrets", "google-token.json")))["refresh_token"]


def dispatch(workflow):
    p = os.path.join(BASE, "secrets", "github-token")
    if not os.path.exists(p):
        log(f"SKIP dispatch {workflow}: no secrets/github-token yet")
        return False
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/actions/workflows/{workflow}/dispatches",
        data=json.dumps({"ref": "main"}).encode(), method="POST",
        headers={"Authorization": "Bearer " + open(p).read().strip(), "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "yt-factory-clock"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            ok = r.status == 204
    except Exception as e:
        log(f"FAIL dispatch {workflow}: HTTP {getattr(e, 'code', '?')}")
        return False
    log(f"DISPATCHED {workflow}")
    return ok


def calendar_tick(C, cal, now):
    t = time.time()
    due = [e for e in C.events(cal, (now - dt.timedelta(hours=6)).isoformat(), (now + dt.timedelta(minutes=2)).isoformat())
           if C.state(e) == "APPROVED"]
    if due and t - last["publish"] > 240:
        log(f"{len(due)} approved post(s) due")
        dispatch("publish.yml")
        last["publish"] = t
    queued = [e for e in C.events(cal, now.isoformat(), (now + dt.timedelta(days=3)).isoformat())
              if C.state(e) == "QUEUED" and (C.spec(e) or {}).get("channel") == "terra"]
    if queued and t - last["produce"] > 1800:
        log(f"{len(queued)} Terra post(s) queued")
        dispatch("produce.yml")
        last["produce"] = t


def trends_tick(now):
    """Trend scan once a day from 09:00 Pakistan time (04:00 UTC), before the 10:23 build session."""
    stamp = os.path.join(BASE, "logs", "trends.last")
    day = now.strftime("%Y-%m-%d")
    if now.hour < 4 or (os.path.exists(stamp) and open(stamp).read().strip() == day):
        return
    if dispatch("trends.yml"):
        open(stamp, "w").write(day)
        dispatch("playlists.yml")   # playlists appear once a theme has 3 public videos


def dashboard_tick(C, cal):
    """Live status for the dashboard every minute; YouTube numbers from GitHub every 30 minutes."""
    import dashboard
    t = time.time()
    if t - last.get("dash", 0) >= 55:
        ids = dashboard.write_all(C, cal)
        last["dash"] = t
        idp = os.path.join(BASE, "logs", "dashboard-ids.json")
        if not os.path.exists(idp):
            json.dump(ids, open(idp, "w"))
    if t - last.get("stats", 0) >= 1800:
        if dispatch("stats.yml"):
            last["stats"] = t


def alive(job):
    ps = subprocess.run(["ps", "-axo", "command"], capture_output=True, text=True).stdout
    return any("worker/shorts.py" in l and job in l for l in ps.splitlines())


def frames_for(job, sp):
    if sp.get("frames"):
        return int(sp["frames"])
    w = json.load(open(os.path.join(job, "words.json")))
    return math.ceil((w["duration"] + 0.5) * 24)


def launch(job, sp, resume=False):
    for l in subprocess.run(["ps", "-axo", "pid,command"], capture_output=True, text=True).stdout.splitlines():
        pid, _, cmd = l.strip().partition(" ")
        if "worker/progress.py" in cmd and job in cmd:
            os.kill(int(pid), 15)  # no duplicate progress watchers on resume
    env = dict(os.environ, HF_HOME=os.path.join(BASE, "cache", "hf"))
    subprocess.Popen([PY, os.path.join(BASE, "worker", "progress.py"), job, str(frames_for(job, sp))], cwd=BASE, env=env,
                     stdout=open(os.path.join(job, "progress.out"), "a"), stderr=subprocess.STDOUT, start_new_session=True)
    subprocess.Popen([PY, os.path.join(BASE, "worker", "shorts.py"), "run", job], cwd=BASE, env=env,
                     stdout=open(os.path.join(job, "run.out"), "a"), stderr=subprocess.STDOUT, start_new_session=True)
    log(f"{'RESUMED' if resume else 'STARTED'} render {os.path.basename(job)}")


def render_tick(C, cal):
    waiting = []
    for job in sorted(glob.glob(os.path.join(JOBS, "*"))):
        if not os.path.isdir(job) or os.path.exists(os.path.join(job, "HOLD")):
            continue
        need = ("spec.json", "narration.wav", "words.json")
        if not all(os.path.exists(os.path.join(job, n)) for n in need):
            continue
        try:   # three.js jobs (Ordinary, Explained from 2 Jan 2027) have no scene.blend
            three = json.load(open(os.path.join(job, "spec.json"))).get("engine") == "threejs"
        except ValueError:
            continue
        if not three and not os.path.exists(os.path.join(job, "scene.blend")):
            continue
        logp = os.path.join(job, "worker.log")
        text = open(logp).read() if os.path.exists(logp) else None
        if text is not None and ("WORKER_DONE" in text or "WORKER_FAILED" in text):
            continue
        sp = json.load(open(os.path.join(job, "spec.json")))
        if text is not None:  # started but not finished
            if alive(job):
                return  # one render at a time
            launch(job, sp, resume=True)
            return
        try:
            ev = C.api("GET", f"{C.CAL}/calendars/{C.urllib.parse.quote(cal)}/events/{sp['event_id']}", C.ws())
            slot = ev["start"].get("dateTime", "9999")
        except Exception:
            slot = "9999"
        waiting.append(((0 if sp.get("priority") else 1), slot, job, sp))   # priority jobs jump the queue
    if waiting:
        _, slot, job, sp = sorted(waiting, key=lambda w: (w[0], w[1]))[0]
        launch(job, sp)


def main():
    google_env()
    from factory import common as C
    cal = C.config()["calendar"]
    log("clock started")
    while True:
        now = dt.datetime.now(dt.timezone.utc)
        for name, fn in (("calendar", lambda: calendar_tick(C, cal, now)), ("trends", lambda: trends_tick(now)), ("dashboard", lambda: dashboard_tick(C, cal)), ("render", lambda: render_tick(C, cal))):
            try:
                fn()
            except Exception as e:
                log(f"ERROR {name}: {type(e).__name__}: {str(e)[:200]}")
        open(BEAT, "w").write(now.isoformat())
        time.sleep(60)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log("CRASH " + traceback.format_exc()[-500:])
        raise
