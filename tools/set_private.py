"""Set one YouTube video to private. Usage: python3 -m tools.set_private <channel> <video_id>"""
import sys

from factory import common as C


def main(channel, vid):
    tok = C.token(C.CHANNEL_TOKEN[channel])
    v = C.api("GET", f"https://www.googleapis.com/youtube/v3/videos?part=status&id={vid}", tok)
    if not v.get("items"):
        print("SET_PRIVATE not found")
        return
    cur = v["items"][0]["status"]
    keep = ("license", "embeddable", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")
    st = {k: cur[k] for k in keep if k in cur}
    st.setdefault("selfDeclaredMadeForKids", False)
    st["privacyStatus"] = "private"
    C.api("PUT", "https://www.googleapis.com/youtube/v3/videos?part=status", tok, {"id": vid, "status": st})
    after = C.api("GET", f"https://www.googleapis.com/youtube/v3/videos?part=status&id={vid}", tok)["items"][0]["status"]["privacyStatus"]
    print("SET_PRIVATE", after)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
