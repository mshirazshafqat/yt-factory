"""Finds QUEUED events in the YT Factory calendar, makes each video, saves it to Drive and marks the event READY.
Run by .github/workflows/produce.yml. Prints counts and PASS/FAIL only."""
import datetime as dt, json, os, re, shutil, sys, tempfile, traceback
from . import common as C

CHANNEL_FOLDER = {"terra": "terra", "ordinary": "ordinary", "machine": "machine"}
PRODUCERS = {}
try:
    from . import terra
    PRODUCERS["terra"] = terra.produce
except Exception as e:
    print(f"FAIL  Terra producer did not load: {type(e).__name__}", flush=True)


def safe_name(s):
    s = re.sub(r"[^\w\s.\-]", "", s.replace(":", " -")).strip()
    return re.sub(r"\s+", " ", s)[:120]


def main():
    cfg = C.config()
    cal = cfg["calendar"]
    now = dt.datetime.now(dt.timezone.utc)
    evs = C.events(cal, (now - dt.timedelta(days=1)).isoformat(), (now + dt.timedelta(days=35)).isoformat())
    queued = [e for e in evs if C.state(e) == "QUEUED"]
    only = os.environ.get("ONLY_CHANNEL")
    limit = int(os.environ.get("MAX_JOBS", "1"))
    C.log(f"INFO  {len(queued)} queued events")
    done = 0
    for ev in queued:
        if done >= limit:
            break
        try:
            sp = C.spec(ev)
        except Exception:
            C.set_state(cal, ev, "FAILED"); C.log("FAIL  spec could not be read"); continue
        if not sp or sp.get("channel") not in PRODUCERS or (only and sp["channel"] != only):
            continue
        done += 1
        C.set_state(cal, ev, "PRODUCING")
        work = tempfile.mkdtemp()
        try:
            out = PRODUCERS[sp["channel"]](sp, work)
            failed = [r for r in out["qc"] if not r[1]]
            start = ev["start"].get("dateTime", "")[:16].replace("T", " ").replace(":", "")
            folder = C.drive_folder(f"{start} {sp['slug']}", cfg["channels"][CHANNEL_FOLDER[sp["channel"]]])
            name = safe_name(sp["title"])
            vid = C.drive_put_big(out["video"], f"{name}.mp4", folder, "video/mp4")
            files = {"video": vid}
            if out.get("thumb"):
                files["thumb"] = C.drive_put_big(out["thumb"], f"{name}.jpg", folder, "image/jpeg")
            if out.get("sheet"):
                C.drive_put_big(out["sheet"], "contact-sheet.jpg", folder, "image/jpeg")
            meta = {"title": sp["title"], "description": out["description"], "tags": sp.get("tags", []), "category": sp.get("category"),
                    "channel": sp["channel"], "slot": ev["start"].get("dateTime"), "files": files}
            C.drive_put_small("metadata.json", folder, json.dumps(meta, indent=2), "application/json")
            C.drive_put_small("licences.csv", folder, out["licences"], "text/csv")
            report = "\n".join(f"{'PASS' if ok else 'FAIL'}  {name_}: {detail}" for name_, ok, detail in out["qc"])
            C.drive_put_small("qc-report.txt", folder, report)
            if out.get("script"):
                C.drive_put_small("script.md", folder, out["script"], "text/markdown")
            if out.get("sources"):
                C.drive_put_small("sources.md", folder, out["sources"], "text/markdown")
            link = f"https://drive.google.com/drive/folders/{folder}"
            head = (f"Drive folder: {link}\n"
                    f"Quality gate: {'all checks passed' if not failed else str(len(failed)) + ' check(s) failed, see qc-report.txt'}\n"
                    f"To approve, rename this event so it starts with APPROVED.\n\n")
            human = re.sub(r"^Drive folder:.*?\n\n", "", C.human_part(ev), flags=re.S)
            desc = head + human + "\n\n" + C.SPEC_MARK + "\n" + json.dumps(sp, indent=1)
            if failed:
                C.set_state(cal, ev, "CHECK", extra_desc=desc)
            else:   # no approval step: upload once made, spaced from the channel's last upload
                C.approve_after_render(cal, ev, (C.spec(ev) or {}).get("channel", "terra"), extra_desc=desc)
            for name_, ok, detail in out["qc"]:
                C.log(f"{'PASS' if ok else 'FAIL'}  {name_}: {detail}")
            C.log("RESULT  video saved to Drive, event marked " + ("APPROVED" if not failed else "CHECK"))
        except Exception as e:
            C.set_state(cal, ev, "FAILED")
            C.log(f"FAIL  production stopped: {type(e).__name__}: {str(e)[:120]}")
            if os.environ.get("DEBUG_TRACE"):
                traceback.print_exc()
        finally:
            shutil.rmtree(work, ignore_errors=True)
    if done == 0:
        C.log("INFO  nothing to make")


if __name__ == "__main__":
    main()
