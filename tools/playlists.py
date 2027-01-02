"""Keep each channel's playlists in order. A theme gets a playlist once it has at least MIN_VIDEOS public uploads;
new matching uploads are added. Runs weekly (dispatched by the Mac clock) and after big upload days.
Quota: list calls cost 1 unit, creating a playlist or adding a video costs 50."""
import re

from factory import common as C

MIN_VIDEOS = 3
YT = "https://www.googleapis.com/youtube/v3"
THEMES = {
    "terra": [("Rain and Thunder Sounds for Sleep", r"rain|thunder|storm"),
              ("Ocean Wave Sounds for Sleep", r"ocean|sea|wave|beach"),
              ("River and Waterfall Sounds", r"waterfall|river|creek|stream"),
              ("Wind and Snow Sounds", r"wind|snow|blizzard"),
              ("Fireplace and Campfire Sounds", r"fire"),
              ("Forest and Nature Sounds", r"forest|nature|night")],
    "ordinary": [("Everyday Science Explained in 3D", r"."),
                 ("Light and Colour Explained", r"sky|light|colou?r|rainbow|sunset"),
                 ("Water and Ice Science", r"water|ice|boil|freez")],
    "relax": [("Breathing Exercises: Calm Down Fast", r"breath|breathe|sigh|4-7-8"),
              ("Pomodoro Study With Me Timers", r"pomodoro|study"),
              ("Guided Meditations", r"meditation|reset|relax")],
    "machine": [("How Machines Work in 3D", r"."),
                ("Engines Explained", r"engine|turbo|diesel|jet|piston"),
                ("How Cars Work", r"brake|car|gearbox|clutch|tyre|wheel|turbo")],
}


def uploads(tok):
    ch = C.api("GET", f"{YT}/channels", tok, params={"part": "contentDetails", "mine": "true"})["items"][0]
    pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    out, page = [], None
    while True:
        p = {"part": "snippet,status", "playlistId": pl, "maxResults": 50}
        if page:
            p["pageToken"] = page
        d = C.api("GET", f"{YT}/playlistItems", tok, params=p)
        for it in d.get("items", []):
            if it.get("status", {}).get("privacyStatus") == "public":
                out.append((it["snippet"]["resourceId"]["videoId"], it["snippet"]["title"]))
        page = d.get("nextPageToken")
        if not page:
            return out


def playlists(tok):
    d = C.api("GET", f"{YT}/playlists", tok, params={"part": "snippet", "mine": "true", "maxResults": 50})
    return {p["snippet"]["title"]: p["id"] for p in d.get("items", [])}


def members(tok, pid):
    out, page = set(), None
    while True:
        p = {"part": "snippet", "playlistId": pid, "maxResults": 50}
        if page:
            p["pageToken"] = page
        d = C.api("GET", f"{YT}/playlistItems", tok, params=p)
        out |= {it["snippet"]["resourceId"]["videoId"] for it in d.get("items", [])}
        page = d.get("nextPageToken")
        if not page:
            return out


def main():
    import os
    failures = 0
    for ch, themes in THEMES.items():
        if not os.environ.get(C.CHANNEL_TOKEN[ch]):
            continue
        tok = C.token(C.CHANNEL_TOKEN[ch])
        vids = uploads(tok)
        have = playlists(tok)
        for title, pat in themes:
            match = [(v, t) for v, t in vids if re.search(pat, t, re.I)]
            if len(match) < MIN_VIDEOS:
                C.log(f"INFO  {ch}: '{title}' has {len(match)} video(s), waiting for {MIN_VIDEOS}")
                continue
            try:
                pid = have.get(title)
                if not pid:
                    pid = C.api("POST", f"{YT}/playlists?part=snippet,status", tok, {
                        "snippet": {"title": title, "description": f"{title}. New videos are added as they come out."},
                        "status": {"privacyStatus": "public"}})["id"]
                    C.log(f"OK    {ch}: created playlist '{title}'")
                    inside = set()   # a brand-new playlist can answer 404 for a while (fix 2 Jan 2027)
                else:
                    inside = members(tok, pid)
                for v, t in match:
                    if v not in inside:
                        try:
                            C.api("POST", f"{YT}/playlistItems?part=snippet", tok, {"snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": v}}})
                            C.log(f"OK    {ch}: added to '{title}'")
                        except C.ApiError as e:
                            if "409" not in str(e):   # 409 alreadyExists: the video is in the playlist already
                                raise
            except C.ApiError as e:   # one playlist failing must not stop the others
                failures += 1
                C.log(f"FAIL  {ch}: '{title}': {e}")
    if failures:
        raise SystemExit(f"{failures} playlist step(s) failed")


if __name__ == "__main__":
    main()
