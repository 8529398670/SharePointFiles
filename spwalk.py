#!/usr/bin/env python3
"""spwalk.py - rclone-style OneDrive/SharePoint walker. Stdlib only.

usage:
  python spwalk.py login                                   # browser login, saves token
  python spwalk.py import <rclone-remote>                  # OR reuse token from rclone.conf
  python spwalk.py ls me                                   # your OneDrive
  python spwalk.py ls wright.sharepoint.com sites/SusukiLab [.pptx]
  python spwalk.py pptx <drive_id> <item_id>               # slide text, partial range reads
"""
import configparser, http.server, io, json, os, re, secrets, sys, time, urllib.error
import urllib.parse, urllib.request, webbrowser, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

CLIENT_ID = "b15665d9-eda6-4092-8539-0eec376afd59"            # rclone's built-in id
CLIENT_SECRET = "PASTE_OUTPUT_OF_rclone_reveal_HERE"
SCOPES = "Files.Read Files.ReadWrite Files.Read.All Files.ReadWrite.All Sites.Read.All offline_access"
REDIRECT = "http://localhost:53682/"
AUTH = "https://login.microsoftonline.com/common/oauth2/v2.0"
GRAPH = "https://graph.microsoft.com/v1.0"
CONF = Path.home() / ".config" / "spwalk.json"
A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


# ---------------- auth ----------------

def post_form(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode())
    try:
        with urllib.request.urlopen(req) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return json.load(e)


def save_refresh(rt):
    CONF.parent.mkdir(parents=True, exist_ok=True)
    CONF.write_text(json.dumps({"refresh_token": rt}))
    os.chmod(CONF, 0o600)


def login():
    state = secrets.token_urlsafe(16)
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab.")

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("localhost", 53682), H)
    url = f"{AUTH}/authorize?" + urllib.parse.urlencode({
        "client_id": CLIENT_ID, "response_type": "code", "redirect_uri": REDIRECT,
        "scope": SCOPES, "state": state, "prompt": "select_account",
    })
    print("Opening browser. If it does not open, go to:\n" + url)
    webbrowser.open(url)
    while "code" not in got and "error" not in got:
        srv.handle_request()
    srv.server_close()
    if got.get("state") != state or "code" not in got:
        raise RuntimeError(got)

    t = post_form(f"{AUTH}/token", {
        "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET, "grant_type": "authorization_code",
        "code": got["code"], "redirect_uri": REDIRECT, "scope": SCOPES,
    })
    if "refresh_token" not in t:
        raise RuntimeError(t)
    save_refresh(t["refresh_token"])
    print(f"Saved token to {CONF}")


def import_rclone(remote):
    p = Path(os.environ.get("RCLONE_CONFIG", Path.home() / ".config" / "rclone" / "rclone.conf"))
    if not p.exists() and os.name == "nt":
        p = Path(os.environ["APPDATA"]) / "rclone" / "rclone.conf"
    c = configparser.ConfigParser()
    c.read(p)
    save_refresh(json.loads(c[remote]["token"])["refresh_token"])
    print(f"Imported refresh token from [{remote}] in {p}")


def get_token():
    if not CONF.exists():
        sys.exit("No token. Run: spwalk.py login   (or: spwalk.py import <remote>)")
    t = post_form(f"{AUTH}/token", {
        "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET, "grant_type": "refresh_token",
        "refresh_token": json.loads(CONF.read_text())["refresh_token"], "scope": SCOPES,
    })
    if "access_token" not in t:
        sys.exit(f"Refresh failed, run login again: {t.get('error_description', t)}")
    save_refresh(t["refresh_token"])  # refresh tokens rotate
    return t["access_token"]


# ---------------- graph ----------------

class Graph:
    def __init__(self, token):
        self.h = {"Authorization": f"Bearer {token}"}

    def get(self, url):
        url = url if url.startswith("http") else GRAPH + url
        while True:
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=self.h)) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code == 429 or e.code >= 500:
                    time.sleep(int(e.headers.get("Retry-After", 5)))
                    continue
                raise

    def pages(self, url):
        while url:
            d = self.get(url)
            yield from d.get("value", [])
            url = d.get("@odata.nextLink")

    def drives(self, host=None, site_path=None):
        if host == "me":
            return [self.get("/me/drive")]
        site = self.get(f"/sites/{host}:/{site_path.strip('/')}")
        return list(self.pages(f"/sites/{site['id']}/drives"))

    def walk(self, drive_id, item_id="root", prefix=""):
        sel = "$select=id,name,size,folder,file,lastModifiedDateTime&$top=999"
        for it in self.pages(f"/drives/{drive_id}/items/{item_id}/children?{sel}"):
            path = f"{prefix}/{it['name']}"
            yield path, it
            if "folder" in it:
                yield from self.walk(drive_id, it["id"], path)


# ---------------- partial pptx read ----------------

class HttpRangeFile(io.RawIOBase):
    def __init__(self, url, size):
        self.url, self.size, self.pos = url, size, 0

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos

    def seek(self, off, whence=0):
        self.pos = {0: off, 1: self.pos + off, 2: self.size + off}[whence]
        return self.pos

    def readinto(self, b):
        if self.pos >= self.size or not len(b):
            return 0
        end = min(self.pos + len(b), self.size) - 1
        req = urllib.request.Request(self.url, headers={"Range": f"bytes={self.pos}-{end}"})
        with urllib.request.urlopen(req) as r:
            data = r.read()
        b[: len(data)] = data
        self.pos += len(data)
        return len(data)


def slide_texts(g, drive_id, item_id):
    it = g.get(f"/drives/{drive_id}/items/{item_id}")
    raw = HttpRangeFile(it["@microsoft.graph.downloadUrl"], int(it["size"]))
    with zipfile.ZipFile(io.BufferedReader(raw, buffer_size=256 * 1024)) as z:
        names = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                       key=lambda n: int(re.findall(r"\d+", n)[-1]))
        for n in names:
            root = ET.fromstring(z.read(n))
            paras = ["".join(t.text or "" for t in p.iter(f"{A_NS}t")) for p in root.iter(f"{A_NS}p")]
            yield n, [p for p in paras if p.strip()]


# ---------------- cli ----------------

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "login":
        login()
    elif a[0] == "import":
        import_rclone(a[1])
    elif a[0] == "ls":
        g = Graph(get_token())
        if a[1] == "me":
            drives, ext = g.drives("me"), (a[2].lower() if len(a) > 2 else "")
        else:
            drives, ext = g.drives(a[1], a[2]), (a[3].lower() if len(a) > 3 else "")
        for d in drives:
            print(f"== {d.get('name', 'OneDrive')}  drive_id={d['id']}")
            for path, it in g.walk(d["id"]):
                if "file" in it and it["name"].lower().endswith(ext):
                    print(f"{it['size']:>12}  {it['lastModifiedDateTime']}  {it['id']}  {path}")
    elif a[0] == "pptx":
        g = Graph(get_token())
        for name, paras in slide_texts(g, a[1], a[2]):
            print(f"--- {name}")
            print("\n".join(paras))
    else:
        sys.exit(__doc__)
