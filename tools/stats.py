"""YouTube numbers for the dashboard, written to Drive "YT Factory/00 Planning/dashboard":
dash-channels.json one row per channel: subscribers, total views, videos, 28-day views and watch hours
dash-videos.json   one row per public video: title, published, views, likes, comments, length
dash-daily.json    one row per channel per day for the last 28 days: views, watch minutes, subscribers gained
Watch time and daily numbers come from the YouTube Analytics API and need its read scope on the channel's token;
without it those fields stay empty and the reason is written into the file."""
import datetime as dt
import json
import re

from factory import common as C

YT = "https://www.googleapis.com/youtube/v3"
YTA = "https://youtubeanalytics.googleapis.com/v2/reports"


def secs(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return sum(int(v or 0) * k for v, k in zip(m.groups(), (3600, 60, 1))) if m else 0


def main():
    channels, videos, daily, notes = [], [], [], []
    end = dt.date.today()
    start = end - dt.timedelta(days=28)
    import os
    for key in ("terra", "ordinary", "machine", "relax"):
        if not os.environ.get(C.CHANNEL_TOKEN[key]):
            continue
        tok = C.token(C.CHANNEL_TOKEN[key])
        ch = C.api("GET", f"{YT}/channels", tok, params={"part": "snippet,statistics,contentDetails", "mine": "true"})["items"][0]
        st = ch["statistics"]
        row = {"channel": ch["snippet"]["title"], "key": key, "subscribers": int(st.get("subscriberCount", 0)),
               "views_total": int(st.get("viewCount", 0)), "videos": int(st.get("videoCount", 0)),
               "views_28d": None, "watch_hours_28d": None, "subs_gained_28d": None}
        try:
            r = C.api("GET", YTA, tok, params={"ids": "channel==MINE", "startDate": start.isoformat(), "endDate": end.isoformat(),
                                              "metrics": "views,estimatedMinutesWatched,subscribersGained", "dimensions": "day", "sort": "day"})
            tv = tm = ts = 0
            for d, v, mins, sg in r.get("rows", []):
                daily.append({"date": d, "channel": row["channel"], "views": v, "watch_minutes": mins, "subs_gained": sg})
                tv += v; tm += mins; ts += sg
            row.update(views_28d=tv, watch_hours_28d=round(tm / 60, 1), subs_gained_28d=ts)
        except Exception as e:
            notes.append(f"{key}: analytics not available ({type(e).__name__})")
        channels.append(row)
        ids, page = [], None
        while True:
            p = {"part": "contentDetails", "playlistId": ch["contentDetails"]["relatedPlaylists"]["uploads"], "maxResults": 50}
            if page:
                p["pageToken"] = page
            d = C.api("GET", f"{YT}/playlistItems", tok, params=p)
            ids += [it["contentDetails"]["videoId"] for it in d.get("items", [])]
            page = d.get("nextPageToken")
            if not page:
                break
        for i in range(0, len(ids), 50):
            d = C.api("GET", f"{YT}/videos", tok, params={"part": "snippet,statistics,contentDetails,status", "id": ",".join(ids[i:i + 50])})
            for v in d.get("items", []):
                if v["status"].get("privacyStatus") != "public":
                    continue
                s = v["statistics"]
                n = secs(v["contentDetails"]["duration"])
                videos.append({"channel": row["channel"], "title": v["snippet"]["title"], "published_utc": v["snippet"]["publishedAt"],
                               "format": "Short" if n <= 180 else "Long", "length_s": n, "views": int(s.get("viewCount", 0)),
                               "likes": int(s.get("likeCount", 0)), "comments": int(s.get("commentCount", 0)),
                               "link": f"https://youtu.be/{v['id']}"})
    root = C.api("GET", f"{C.DRIVE}/files", C.ws(), params={"q": "name = 'YT Factory' and 'root' in parents and trashed = false", "fields": "files(id)"})["files"][0]["id"]
    folder = C.drive_folder("dashboard", C.drive_find("00 Planning", root))
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for name, rows in (("dash-channels.json", channels), ("dash-videos.json", sorted(videos, key=lambda r: r["published_utc"], reverse=True)),
                       ("dash-daily.json", daily)):
        C.drive_put_small(name, folder, json.dumps({"updated": now, "notes": notes, "rows": rows}), "text/plain")
    print(f"STATS_OK channels={len(channels)} videos={len(videos)} daily={len(daily)} notes={len(notes)}")


if __name__ == "__main__":
    main()
