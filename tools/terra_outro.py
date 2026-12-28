"""Add the like-and-subscribe card to Terra videos that were built before the outro existed.
Processes Terra posts in the next 10 days that are READY, CHECK or APPROVED and not marked outro in metadata.json."""
import datetime as dt
import json
import os
import re
import subprocess
import tempfile

from factory import common as C
from factory import outro


def dur(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return float(out.strip())


def main():
    cfg = C.config()
    cal = cfg["calendar"]
    now = dt.datetime.now(dt.timezone.utc)
    evs = C.events(cal, now.isoformat(), (now + dt.timedelta(days=10)).isoformat())
    todo = [e for e in evs if "| Terra Drift |" in e.get("summary", "") and C.state(e) in ("READY", "CHECK", "APPROVED")]
    C.log(f"INFO  {len(todo)} Terra post(s) to check")
    ov = tempfile.mkdtemp()
    outro.frames(ov, "terra", fps=24, seconds=4.0)
    for ev in todo:
        m = re.search(r"drive\.google\.com/drive/folders/([\w-]+)", ev.get("description", "") or "")
        if not m:
            continue
        folder = m.group(1)
        mid = C.drive_find("metadata.json", folder)
        meta = json.loads(C.api("GET", f"{C.DRIVE}/files/{mid}?alt=media", C.ws(), raw=True))
        slot = ev["start"].get("dateTime", "")[:10]
        if meta.get("outro"):
            C.log(f"INFO  {slot}: outro already there")
            continue
        work = tempfile.mkdtemp()
        vid = meta["files"]["video"]
        name = C.api("GET", f"{C.DRIVE}/files/{vid}", C.ws(), params={"fields": "name"})["name"]
        src = C.drive_download(vid, os.path.join(work, "in.mp4"))
        total = dur(src)
        st = max(0, total - 22)
        out = os.path.join(work, "out.mp4")
        fc = (f"[1:v]setpts=PTS+{st:.2f}/TB,fade=t=out:st={total - 2.5:.2f}:d=2:alpha=1[ov];"
              f"[0:v][ov]overlay=eof_action=repeat:enable='gte(t,{st:.2f})',format=yuv420p[v]")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-framerate", "24", "-i", os.path.join(ov, "ov_%04d.png"),
                        "-filter_complex", fc, "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                        "-c:a", "copy", "-movflags", "+faststart", out], check=True)
        if abs(dur(out) - total) > 1.0:
            C.log(f"FAIL  {slot}: length changed, keeping the original")
            continue
        new_id = C.drive_put_big(out, name, folder, "video/mp4")
        meta["files"]["video"] = new_id
        meta["outro"] = True
        C.drive_put_small("metadata.json", folder, json.dumps(meta, indent=2), "application/json")
        C.log(f"OK    {slot}: outro added ({total:.0f} s)")


if __name__ == "__main__":
    main()
