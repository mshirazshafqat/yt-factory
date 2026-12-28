"""Delete one YouTube video for good. Usage: python3 -m tools.delete_video <channel> <video_id>"""
import sys

from factory import common as C


def main(channel, vid):
    tok = C.token(C.CHANNEL_TOKEN[channel])
    found = C.api("GET", f"https://www.googleapis.com/youtube/v3/videos?part=id&id={vid}", tok).get("items")
    if not found:
        print("DELETE not found on this channel")
        return
    C.api("DELETE", f"https://www.googleapis.com/youtube/v3/videos?id={vid}", tok, raw=True)
    left = C.api("GET", f"https://www.googleapis.com/youtube/v3/videos?part=id&id={vid}", tok).get("items")
    print("DELETE done" if not left else "DELETE still there")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
