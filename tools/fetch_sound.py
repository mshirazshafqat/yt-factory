"""Fetch CC0 field recordings from Freesound (key is a GitHub secret) into Drive "00 Planning/assets/sounds",
so the Mac can download them. Usage: python3 -m tools.fetch_sound "<query>" [count] [min_seconds]"""
import json, os, sys, tempfile, urllib.request
from factory import common as C
from factory import terra

def main(query, count=3, min_s=120):
    print("SEARCH", query, flush=True)
    cands = [c for c in terra.freesound_audio(query, allow_animals=False, min_s=min_s)
             if c["licence"] == "CC0 1.0" and c["size"] <= 480 * 1000]   # 3-8 min: the Freesound CDN serves about 75 KB/s
    print("CANDIDATES", len(cands), flush=True)
    if not cands:
        print("NO_CC0_MATCH"); return
    root = C.api("GET", f"{C.DRIVE}/files", C.ws(), params={"q": "name = 'YT Factory' and 'root' in parents and trashed = false", "fields": "files(id)"})["files"][0]["id"]
    planning = C.drive_find("00 Planning", root)
    sounds = C.drive_folder("sounds", C.drive_folder("assets", planning))
    index = []
    for i, c in enumerate(cands[:count]):
        name = f"{query.replace(' ', '-')}-{i + 1}.mp3"
        tmp = os.path.join(tempfile.mkdtemp(), name)
        print("DOWNLOAD", i + 1, c["size"] // 1000, "s", flush=True)
        import subprocess
        r = subprocess.run(["curl", "-sSfL", "--max-time", "540", "--retry", "2", "-A", "yt-factory/1.0", "-o", tmp, c["url"]])
        if r.returncode or not os.path.exists(tmp) or os.path.getsize(tmp) < 100000:
            print("DOWNLOAD_FAILED", i + 1, flush=True); continue
        print("UPLOAD", i + 1, os.path.getsize(tmp) // 1024, "KB", flush=True)
        C.drive_put_big(tmp, name, sounds, "audio/mpeg")
        index.append({"file": name, "title": c["title"], "artist": c["artist"], "licence": c["licence"], "page": c["page"], "seconds": c["size"] // 1000})
        print("SOUND_OK", name, c["licence"], c["size"] // 1000, "s", c["page"], flush=True)
    C.drive_put_small(f"{query.replace(' ', '-')}.json", sounds, json.dumps(index, indent=1), "application/json")

if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3, int(sys.argv[3]) if len(sys.argv) > 3 else 120)
