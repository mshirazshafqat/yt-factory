"""Daily trend scan. Writes "00 Planning/trends/<date>.md" in Drive and prints a short summary.
Sources (all free, no login): Google Trends daily trending searches (several countries), YouTube most popular
videos (several countries, by category), Wikipedia most-read pages (yesterday and the last 7 days), Reddit top
posts of the day and week in topic subreddits, and X trends via trends24. Instagram and TikTok have no open
trend feed; the build session covers them with web search."""
import datetime as dt
import html
import json
import re
import urllib.parse
import urllib.request
from collections import Counter

from factory import common as C

GEOS = ["US", "GB", "IN", "CA", "AU", "PK"]
YT_REGIONS = ["US", "GB", "IN"]
YT_CATS = {"28": "Science & Technology", "2": "Autos & Vehicles", "27": "Education", "": "All"}
SUBS = ["todayilearned", "explainlikeimfive", "science", "interestingasfuck", "Damnthatsinteresting", "cars",
        "Engineering", "mechanicalgifs", "space", "sleep", "NatureIsFuckingLit", "popular"]
X_PAGES = {"Worldwide": "https://trends24.in/", "US": "https://trends24.in/united-states/", "UK": "https://trends24.in/united-kingdom/"}
UA = {"User-Agent": "Mozilla/5.0 (yt-factory trend scan; +https://github.com/mshirazshafqat/yt-factory)"}


def fetch(url, timeout=30):
    r = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(r, timeout=timeout) as f:
        return f.read().decode("utf-8", "replace")


def google_trends():
    out = {}
    for g in GEOS:
        try:
            x = fetch(f"https://trends.google.com/trending/rss?geo={g}")
            items = re.findall(r"<item>.*?<title>(.*?)</title>.*?<ht:approx_traffic>(.*?)</ht:approx_traffic>", x, re.S)
            out[g] = [(html.unescape(t), tr) for t, tr in items[:20]]
        except Exception as e:
            out[g] = [("(failed: %s)" % type(e).__name__, "")]
    return out


def youtube_popular():
    tok = C.token(C.CHANNEL_TOKEN["machine"])
    out = {}
    for reg in YT_REGIONS:
        for cat, name in YT_CATS.items():
            params = {"part": "snippet,statistics", "chart": "mostPopular", "regionCode": reg, "maxResults": 25}
            if cat:
                params["videoCategoryId"] = cat
            try:
                d = C.api("GET", "https://www.googleapis.com/youtube/v3/videos", tok, params=params)
                out[f"{reg} {name}"] = [(v["snippet"]["title"], int(v["statistics"].get("viewCount", 0)), v["snippet"]["channelTitle"])
                                        for v in d.get("items", [])]
            except Exception as e:
                out[f"{reg} {name}"] = [("(not available: %s)" % type(e).__name__, 0, "")]
    return out


def wikipedia(days):
    cnt = Counter()
    today = dt.date.today()
    for k in range(1, days + 1):
        d = today - dt.timedelta(days=k)
        try:
            j = json.loads(fetch(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/en.wikipedia/all-access/{d:%Y/%m/%d}"))
            for a in j["items"][0]["articles"][:200]:
                t = a["article"]
                if t.startswith(("Special:", "Main_Page", "Wikipedia:", "File:", "Portal:")) or t in ("-", "Search"):
                    continue
                cnt[t.replace("_", " ")] += a["views"]
        except Exception:
            continue
    return cnt.most_common(30)


def reddit():
    out = {}
    for s in SUBS:
        for t in ("day", "week"):
            try:
                j = json.loads(fetch(f"https://www.reddit.com/r/{s}/top.json?t={t}&limit=10"))
                out[f"r/{s} ({t})"] = [(c["data"]["title"][:140], c["data"]["score"]) for c in j["data"]["children"]]
            except Exception as e:
                out[f"r/{s} ({t})"] = [("(blocked: %s)" % type(e).__name__, 0)]
                break
    return out


def x_trends():
    out = {}
    for name, url in X_PAGES.items():
        try:
            x = fetch(url)
            first = x.split('class="trend-card__list"', 1)
            names = re.findall(r'class="trend-link"[^>]*>(.*?)</a>', first[1] if len(first) > 1 else x)
            out[name] = [html.unescape(n) for n in names[:25]]
        except Exception as e:
            out[name] = ["(failed: %s)" % type(e).__name__]
    return out


def main():
    day = dt.date.today().isoformat()
    lines = [f"# Trend scan {day}", "",
             "Use with care: only family-safe, evergreen-friendly topics that fit a channel. No news about real people, tragedies or politics.", ""]
    lines.append("## Google Trends (daily trending searches)")
    for g, items in google_trends().items():
        lines.append(f"- **{g}**: " + "; ".join(f"{t} ({tr})" if tr else t for t, tr in items))
    lines += ["", "## YouTube most popular"]
    for k, items in youtube_popular().items():
        lines.append(f"- **{k}**: " + "; ".join(f"{t} [{v:,} views]" for t, v, _ in items[:15]))
    lines += ["", "## Wikipedia most read, yesterday"] + [f"- {t} ({v:,})" for t, v in wikipedia(1)[:20]]
    lines += ["", "## Wikipedia most read, last 7 days"] + [f"- {t} ({v:,})" for t, v in wikipedia(7)[:25]]
    lines += ["", "## Reddit top posts"]
    for k, items in reddit().items():
        lines.append(f"- **{k}**: " + "; ".join(f"{t} ({sc:,})" for t, sc in items[:8]))
    lines += ["", "## X (Twitter) trends via trends24"]
    for k, items in x_trends().items():
        lines.append(f"- **{k}**: " + "; ".join(items))
    text = "\n".join(lines) + "\n"
    cfg_root = C.api("GET", f"{C.DRIVE}/files", C.ws(), params={"q": "name = 'YT Factory' and 'root' in parents and trashed = false", "fields": "files(id)"})["files"][0]["id"]
    planning = C.drive_find("00 Planning", cfg_root)
    folder = C.drive_folder("trends", planning)
    C.drive_put_small(f"{day}.md", folder, text, "text/markdown")
    print(f"TRENDS_OK {day}: {len(text)} chars written to Drive")
    blocked = [l for l in lines if "(blocked" in l or "(failed" in l or "(not available" in l]
    print(f"sources with problems: {len(blocked)}")


if __name__ == "__main__":
    main()
