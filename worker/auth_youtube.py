"""One-time YouTube sign-in for a channel (usage: auth_youtube.py <key>, e.g. relax).
Saves the refresh token to secrets/yt-<key>-token.json and copies it to the clipboard so Shiraz can paste it
into the GitHub secret YT_REFRESH_TOKEN_<KEY>. Never prints the token.
Based on the one-time Google sign-in for the Mac worker.
Reads the OAuth client file Shiraz put in secrets/, opens the browser once, and saves a refresh token
to secrets/google-token.json (readable only by this user). Never prints secrets."""
import glob, http.server, json, os, secrets, stat, sys, threading, urllib.parse, urllib.request, webbrowser

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRETS = os.path.join(BASE, "secrets")
KEY = sys.argv[1] if len(sys.argv) > 1 else "relax"
TOKEN = os.path.join(SECRETS, f"yt-{KEY}-token.json")
REDIRECT = "http://localhost:8765/"
SCOPES = "https://www.googleapis.com/auth/youtube https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/yt-analytics.readonly"


def client():
    files = sorted(glob.glob(os.path.join(SECRETS, "client_secret*.json")))
    if not files:
        sys.exit("No client_secret*.json in secrets/. Drop the file you downloaded from Google Cloud there first.")
    c = json.load(open(files[0]))
    return c.get("web") or c.get("installed")


def main():
    c = client()
    state = secrets.token_urlsafe(16)
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] == state and "code" in q:
                got["code"] = q["code"][0]
                msg = "Signed in. You can close this tab and go back to Claude."
            else:
                msg = "Sign-in did not finish. Close this tab and try again."
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
            self.wfile.write(f"<html><body style='font-family:sans-serif;padding:40px'><h2>YT Factory</h2><p>{msg}</p></body></html>".encode())
        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("localhost", 8765), H)
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": c["client_id"], "redirect_uri": REDIRECT, "response_type": "code", "scope": SCOPES,
        "access_type": "offline", "prompt": "select_account consent", "state": state})
    webbrowser.open(url)
    print("Browser opened for Google sign-in. Waiting up to 10 minutes...", flush=True)
    srv.timeout = 600
    srv.handle_request()
    if "code" not in got:
        sys.exit("No sign-in received.")
    data = urllib.parse.urlencode({"code": got["code"], "client_id": c["client_id"], "client_secret": c["client_secret"],
                                   "redirect_uri": REDIRECT, "grant_type": "authorization_code"}).encode()
    tok = json.load(urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=data), timeout=30))
    if "refresh_token" not in tok:
        sys.exit("Google did not return a refresh token. Run again.")
    with open(TOKEN, "w") as f:
        json.dump({"refresh_token": tok["refresh_token"], "scopes": SCOPES}, f)
    os.chmod(TOKEN, stat.S_IRUSR | stat.S_IWUSR)
    import subprocess
    subprocess.run(["pbcopy"], input=tok["refresh_token"], text=True)
    who = json.load(urllib.request.urlopen(urllib.request.Request(
        "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
        headers={"Authorization": "Bearer " + tok["access_token"]}), timeout=30))
    title = (who.get("items") or [{}])[0].get("snippet", {}).get("title", "?")
    print(f"SIGNIN_OK channel={title} (refresh token copied to clipboard)", flush=True)


if __name__ == "__main__":
    main()
