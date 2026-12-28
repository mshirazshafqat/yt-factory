"""Post to X with the account's own API keys (OAuth 1.0a user context). Text only, with the YouTube link:
X shows the link as a card with the thumbnail, which sends people to the video.
Keys come from the environment: X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_SECRET. Never logged."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.parse
import urllib.request

URL = "https://api.x.com/2/tweets"


def ready():
    return all(os.environ.get(k) for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET"))


def _q(s):
    return urllib.parse.quote(str(s), safe="~")


def post(text):
    oauth = {"oauth_consumer_key": os.environ["X_API_KEY"], "oauth_nonce": secrets.token_hex(16),
             "oauth_signature_method": "HMAC-SHA1", "oauth_timestamp": str(int(time.time())),
             "oauth_token": os.environ["X_ACCESS_TOKEN"], "oauth_version": "1.0"}
    base = "&".join(["POST", _q(URL), _q("&".join(f"{_q(k)}={_q(v)}" for k, v in sorted(oauth.items())))])
    key = f"{_q(os.environ['X_API_SECRET'])}&{_q(os.environ['X_ACCESS_SECRET'])}"
    oauth["oauth_signature"] = base64.b64encode(hmac.new(key.encode(), base.encode(), hashlib.sha1).digest()).decode()
    auth = "OAuth " + ", ".join(f'{_q(k)}="{_q(v)}"' for k, v in sorted(oauth.items()))
    req = urllib.request.Request(URL, data=json.dumps({"text": text}).encode(), method="POST",
                                 headers={"Authorization": auth, "Content-Type": "application/json", "User-Agent": "yt-factory"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())["data"]["id"]
