"""YouTube autocomplete for a list of seeds (plus seed + a..z), written to keywords.json.
Usage: python3 tools/keywords.py "seed one|seed two" [expand]"""
import json, sys, time, urllib.parse, urllib.request

def suggest(q):
    url = "https://suggestqueries.google.com/complete/search?" + urllib.parse.urlencode({"client": "firefox", "ds": "yt", "hl": "en", "gl": "us", "q": q})
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=15) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))[1]
        except Exception:
            time.sleep(2)
    return []

seeds = [s.strip() for s in sys.argv[1].split("|") if s.strip()]
expand = len(sys.argv) > 2 and sys.argv[2] == "expand"
out = {}
for s in seeds:
    rows = suggest(s)
    if expand:
        for c in "abcdefghijklmnopqrstuvwxyz":
            rows += [x for x in suggest(f"{s} {c}") if x not in rows]
            time.sleep(0.15)
    out[s] = rows
    time.sleep(0.3)
json.dump(out, open("keywords.json", "w"), indent=1)
for k, v in out.items():
    print("KW " + json.dumps([k, v]), flush=True)
print("KEYWORDS_OK", sum(len(v) for v in out.values()))
