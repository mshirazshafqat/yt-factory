"""Shows render progress in the calendar event title, e.g. 'PRODUCING 42% (done ~05:10) | ...'.
Runs beside a render until worker.log says WORKER_DONE or WORKER_FAILED.
Usage: env/bin/python worker/progress.py <job_dir> <total_frames>"""
import glob, json, os, sys, time
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)


def google_env():
    c = json.load(open(sorted(glob.glob(os.path.join(BASE, "secrets", "client_secret*.json")))[0]))
    c = c.get("web") or c.get("installed")
    os.environ["GOOGLE_CLIENT_ID"] = c["client_id"]; os.environ["GOOGLE_CLIENT_SECRET"] = c["client_secret"]
    os.environ["GOOGLE_REFRESH_TOKEN_WORKSPACE"] = json.load(open(os.path.join(BASE, "secrets", "google-token.json")))["refresh_token"]


def main(job, total):
    google_env()
    from factory import common as C
    spec = json.load(open(os.path.join(job, "spec.json")))
    cal = C.config()["calendar"]
    url = f"{C.CAL}/calendars/{C.urllib.parse.quote(cal)}/events/{spec['event_id']}"
    hist = []
    while True:
        log = open(os.path.join(job, "worker.log")).read() if os.path.exists(os.path.join(job, "worker.log")) else ""
        if "WORKER_DONE" in log or "WORKER_FAILED" in log:
            if "WORKER_FAILED" in log:
                ev = C.api("GET", url, C.ws()); C.set_state(cal, ev, "FAILED")
            return
        n = len(glob.glob(os.path.join(job, "frames", "f_*.jpg")))
        hist.append((time.time(), n)); hist = hist[-10:]
        if "render done" in log:
            label = "PRODUCING editing"
        elif n and len(hist) >= 2 and hist[-1][1] > hist[0][1]:
            rate = (hist[-1][0] - hist[0][0]) / (hist[-1][1] - hist[0][1])
            eta = time.strftime("%H:%M", time.localtime(time.time() + rate * (total - n)))
            label = f"PRODUCING {int(100 * n / total)}% (done ~{eta})"
        else:
            label = f"PRODUCING {int(100 * n / total)}%"
        try:
            ev = C.api("GET", url, C.ws())
            C.set_state(cal, ev, label)
        except Exception:
            pass
        time.sleep(180)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
