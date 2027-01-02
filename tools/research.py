"""Topic research for YT Factory (Shiraz, 2 Jan 2027). Collects the numbers; Claude only judges the shortlist.

Usage (on the Mac):  env/bin/python tools/research.py <channel> [max_api_checks=15]
Reads   channels/seeds/<channel>.txt   (one seed per line; first line is the Trends anchor)
Writes  research/<date>-<channel>.csv and .md

Steps for every run, so results are comparable week to week:
 1. Autocomplete: YouTube and Google suggestions for every seed and 6 question forms of it.
 2. Google Trends (YouTube search, past 90 days, worldwide): each candidate against the same anchor,
    plus rising related searches (new candidates).
 3. Proof on YouTube (API, the top candidates only): Shorts from the past 90 days, top and median views,
    and the best views-per-subscriber ratio (an outlier means the topic itself travels).
 4. Score 0-5 on demand, autocomplete, proof and outlier; fit and sources are judged by hand after.
Nothing is posted anywhere. YouTube API cost: about 102 units per checked candidate.
"""
import csv, datetime as dt, glob, json, math, os, re, statistics, sys, time, urllib.parse, urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "Mozilla/5.0"}
YT = "https://www.googleapis.com/youtube/v3"
FORMS = ["how does {}", "how do {}", "why does {}", "why do {}", "what happens {}", "{} explained"]


def get_json(url, headers=None, tries=3):
    for i in range(tries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=headers or UA), timeout=25)
            return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(3 * (i + 1))


STOP = set("how does do did why what is are a an the work works working explained happens happen when can can't cant you your in on of for to and with me my 3d animation".split())


def subject(k):
    """'how does a clutch work' -> 'clutch'; Trends scores question phrases as 0, so it measures the subject."""
    w = [x for x in re.findall(r"[a-z0-9'-]+", k.lower()) if x not in STOP]
    return " ".join(w[:3]) or k


def autocomplete(q, yt=True):
    u = "https://suggestqueries.google.com/complete/search?client=firefox&hl=en&gl=US" + ("&ds=yt" if yt else "") + "&q=" + urllib.parse.quote(q)
    try:
        return get_json(u)[1]
    except Exception:
        return []


def expand(seeds):
    """candidate -> {"yt": best rank in YouTube autocomplete, "g": best rank in Google autocomplete}"""
    cand = {}
    for s in seeds:
        queries = [s] + [f.format(s) for f in FORMS if not s.startswith(f.split("{")[0].strip())]
        for q in queries[:4]:
            for src, yt in (("yt", True), ("g", False)):
                for rank, sug in enumerate(autocomplete(q, yt)):
                    sug = sug.strip().lower()
                    if len(sug.split()) < 3 or len(sug) > 70:
                        continue
                    c = cand.setdefault(sug, {"yt": 99, "g": 99, "seed": s})
                    c[src] = min(c[src], rank + 1)
            time.sleep(0.3)
    return cand


def trends(anchor, words):
    """Average interest on YouTube search over 90 days, relative to the anchor (anchor = 100)."""
    from pytrends.request import TrendReq
    p = TrendReq(hl="en-US", tz=0, timeout=(10, 25))
    out, rising = {}, {}
    for i in range(0, len(words), 4):
        batch = [anchor] + words[i:i + 4]
        for attempt in range(3):
            try:
                p.build_payload(batch, timeframe="today 3-m", geo="", gprop="youtube")
                df = p.interest_over_time()
                a = float(df[anchor].mean()) if len(df) else 0
                for w in batch[1:]:
                    out[w] = round(100 * float(df[w].mean()) / a, 1) if a else 0.0
                rq = p.related_queries()
                for w in batch[1:]:
                    r = rq.get(w, {}).get("rising")
                    if r is not None:
                        for q, v in zip(r["query"], r["value"]):
                            rising[q.lower()] = max(rising.get(q.lower(), 0), int(v))
                break
            except Exception as e:
                if attempt == 2:
                    print("WARN  trends:", type(e).__name__, "for", batch[1:])
                time.sleep(20 * (attempt + 1))
        time.sleep(4)
    return out, rising


def yt_token():
    cs = json.load(open(sorted(glob.glob(os.path.join(BASE, "secrets", "client_secret*.json")))[0]))
    cs = cs.get("web") or cs.get("installed")
    rt = json.load(open(os.path.join(BASE, "secrets", "yt-relax-token.json")))["refresh_token"]
    body = urllib.parse.urlencode({"client_id": cs["client_id"], "client_secret": cs["client_secret"],
                                   "refresh_token": rt, "grant_type": "refresh_token"}).encode()
    return json.loads(urllib.request.urlopen("https://oauth2.googleapis.com/token", body, timeout=30).read())["access_token"]


def proof(tok, q):
    h = {"Authorization": f"Bearer {tok}"}
    after = (dt.datetime.utcnow() - dt.timedelta(days=90)).strftime("%Y-%m-%dT00:00:00Z")
    s = get_json(f"{YT}/search?" + urllib.parse.urlencode({"part": "snippet", "q": q, "type": "video", "videoDuration": "short",
                 "publishedAfter": after, "order": "relevance", "maxResults": 25}), h)
    # only videos that are about this subject: the title must name it (a jet-engine accident clip is not proof)
    key = [w for w in subject(q).split() if len(w) > 2]
    ids = [i["id"]["videoId"] for i in s.get("items", []) if any(w.rstrip("s") in i["snippet"]["title"].lower() for w in key)][:10]
    if not ids:
        return {"top": 0, "median5": 0, "outlier": 0.0, "over100k": 0, "best": ""}
    v = get_json(f"{YT}/videos?part=statistics,snippet&id={','.join(ids)}", h)["items"]
    chans = list({x["snippet"]["channelId"] for x in v})
    c = get_json(f"{YT}/channels?part=statistics&id={','.join(chans)}", h)["items"]
    subs = {x["id"]: int(x["statistics"].get("subscriberCount", 0) or 0) for x in c}
    views = sorted(((int(x["statistics"].get("viewCount", 0)), x) for x in v), key=lambda t: -t[0])
    ratio = max((vw / max(subs.get(x["snippet"]["channelId"], 0), 1000) for vw, x in views), default=0)
    best = views[0][1]
    return {"top": views[0][0], "median5": int(statistics.median([vw for vw, _ in views[:5]])), "outlier": round(ratio, 1),
            "over100k": sum(vw >= 100_000 for vw, _ in views), "best": f"{best['snippet']['title'][:60]} (youtu.be/{best['id']})"}


def score(r):
    demand = min(5, round(math.log10(1 + r["trends"]) * 2.5, 1)) if r["trends"] else 0
    ac = 5 if r["yt"] <= 2 else 4 if r["yt"] <= 4 else 3 if r["yt"] <= 7 else 1 if r["g"] < 99 else 0
    pr = min(5, round(max(0, math.log10(1 + r.get("median5", 0)) - 4) * 1.67, 1))  # 10k -> 0, 10M -> 5
    ol = min(5, round(math.log10(1 + r.get("outlier", 0)) * 1.67, 1))            # 1000x subs -> 5
    return demand, ac, pr, ol, round(0.3 * demand + 0.2 * ac + 0.3 * pr + 0.2 * ol, 2)


def main():
    ch = sys.argv[1]
    n_api = int(sys.argv[2]) if len(sys.argv) > 2 else 15
    seeds = [l.strip().lower() for l in open(os.path.join(BASE, "channels", "seeds", f"{ch}.txt")) if l.strip() and not l.startswith("#")]
    anchor = seeds[0]
    print(f"INFO  {ch}: {len(seeds)} seeds, anchor '{anchor}'")
    cand = expand(seeds)
    # keep what YouTube itself suggests, plus strong Google-only phrases
    pool = sorted(cand, key=lambda k: (cand[k]["yt"], cand[k]["g"]))
    pool = [k for k in pool if cand[k]["yt"] < 99 or cand[k]["g"] <= 3][:60]
    print(f"INFO  autocomplete: {len(cand)} phrases, {len(pool)} kept")
    subs = sorted({subject(k) for k in pool} - {subject(anchor)})
    tr, rising = trends(subject(anchor), subs)
    tr[subject(anchor)] = 100.0
    rows = [dict(keyword=k, subject=subject(k), yt=cand[k]["yt"], g=cand[k]["g"], seed=cand[k]["seed"], trends=tr.get(subject(k), 0.0)) for k in pool]
    for r in rows:
        r["demand"], r["ac"], *_ = score(r)
    rows.sort(key=lambda r: -(r["demand"] * 0.6 + r["ac"] * 0.4))
    try:
        tok = yt_token()
        for r in rows[:n_api]:
            r.update(proof(tok, r["keyword"]))
    except Exception as e:
        print("WARN  YouTube proof step stopped:", type(e).__name__, str(e)[:120])
    for r in rows:
        r["demand"], r["ac"], r["proof"], r["outl"], r["score"] = score(r)
    rows.sort(key=lambda r: -r["score"])
    os.makedirs(os.path.join(BASE, "research"), exist_ok=True)
    stem = os.path.join(BASE, "research", f"{dt.date.today():%Y-%m-%d}-{ch}")
    cols = ["score", "keyword", "subject", "demand", "ac", "proof", "outl", "trends", "yt", "g", "top", "median5", "outlier", "over100k", "best", "seed"]
    with open(stem + ".csv", "w", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    with open(stem + ".md", "w") as f:
        f.write(f"# Research {ch} {dt.date.today():%d %b %Y}\nTrends (YouTube search, 90 days) compare each subject with '{subject(anchor)}' = 100. Proof counts only Shorts whose title names the subject. Scores 0-5.\n\n")
        f.write("| # | keyword | score | demand | autocomplete | proof | outlier | trends | median views (90 d Shorts) | best subs ratio | top video |\n|---|---|---|---|---|---|---|---|---|---|---|\n")
        for i, r in enumerate(rows[:25], 1):
            f.write(f"| {i} | {r['keyword']} | {r['score']} | {r['demand']} | {r['ac']} (YT #{r['yt'] if r['yt'] < 99 else '-'}) | {r['proof']} | {r['outl']} | "
                    f"{r['trends']} | {r.get('median5', '')} | {r.get('outlier', '')} | {r.get('best', '')} |\n")
        f.write("\n## Rising searches (Trends, new candidates)\n" + "\n".join(f"- {q}: +{v}%" for q, v in sorted(rising.items(), key=lambda t: -t[1])[:15]) + "\n")
    print(f"OK    wrote {stem}.md ({len(rows)} rows, {min(n_api, len(rows))} checked on YouTube)")


if __name__ == "__main__":
    main()
