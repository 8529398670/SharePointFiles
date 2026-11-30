"""OAuth against rclone's built-in OneDrive app: browser login, token refresh, rclone import.

Each named account in the config has its own refresh token."""
import base64
import configparser
import http.server
import json
import secrets
import sys
import urllib.parse
import webbrowser

import requests


def _base(cfg):
    return f"https://login.microsoftonline.com/{cfg.auth['tenant']}/oauth2/v2.0"


def _redirect(cfg):
    return f"http://localhost:{cfg.auth['redirect_port']}/"


def _token_request(cfg, **form):
    r = requests.post(f"{_base(cfg)}/token", data={
        "client_id": cfg.auth["client_id"], "client_secret": cfg.client_secret,
        "scope": cfg.auth["scopes"], **form,
    }, timeout=60)
    try:
        return r.json()
    except ValueError:
        return {"error": f"HTTP {r.status_code}", "error_description": r.text[:200]}


def token_username(access_token):
    """User name from a work/school access token (a JWT); "" for opaque personal-account tokens."""
    try:
        body = access_token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except (IndexError, ValueError):
        return ""
    return claims.get("upn") or claims.get("preferred_username") or claims.get("unique_name") or ""


def _check_user(cfg, account, username):
    """Refuse a token for a different user than the one this account was logged in as."""
    known = cfg.accounts.get(account, {}).get("username")
    if known and username and known.lower() != username.lower():
        sys.exit(f"Account [{account}] is {known}, but this login is {username}. "
                 f"Use another account name, e.g.: sharepointfiles login <new-name>")


def login(cfg, account):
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

    cfg.client_secret  # fail before opening the browser if it is missing
    srv = http.server.HTTPServer(("localhost", int(cfg.auth["redirect_port"])), H)
    url = f"{_base(cfg)}/authorize?" + urllib.parse.urlencode({
        "client_id": cfg.auth["client_id"], "response_type": "code", "redirect_uri": _redirect(cfg),
        "scope": cfg.auth["scopes"], "state": state, "prompt": "select_account",
    })
    print("Opening browser. If it does not open, go to:\n" + url)
    webbrowser.open(url)
    while "code" not in got and "error" not in got:
        srv.handle_request()
    srv.server_close()
    if got.get("state") != state or "code" not in got:
        raise RuntimeError(got)

    t = _token_request(cfg, grant_type="authorization_code", code=got["code"],
                       redirect_uri=_redirect(cfg))
    if "refresh_token" not in t:
        raise RuntimeError(t)
    user = token_username(t.get("access_token", ""))
    _check_user(cfg, account, user)
    cfg.save_refresh(account, t["refresh_token"], user)
    print(f"Saved login for account [{account}]{' (' + user + ')' if user else ''} to {cfg.path}")


def get_token(cfg, account=None):
    account, a = cfg.account(account)
    old_rt = a["refresh_token"]
    t = _token_request(cfg, grant_type="refresh_token", refresh_token=old_rt)
    if "access_token" not in t:
        sys.exit(f"Refresh failed for account [{account}], run: sharepointfiles login {account}\n"
                 f"{t.get('error_description', t)}")
    new_rt = t.get("refresh_token")
    user = "" if a.get("username") else token_username(t["access_token"])
    if (new_rt and new_rt != old_rt) or user:
        # refresh tokens rotate; keep the old one if none was issued
        cfg.save_refresh(account, new_rt or old_rt, user)
    return t["access_token"]


def import_rclone(cfg, remote, account=None):
    p = cfg.rclone_conf
    c = configparser.ConfigParser()
    c.read(p)
    if remote not in c:
        sys.exit(f"No [{remote}] in {p}")
    s = c[remote]
    if s.get("type") != "onedrive" or not s.get("drive_id"):
        sys.exit(f"[{remote}] is not a onedrive remote with a drive_id")
    account = account or cfg.auth.get("default_account") or "default"
    cfg.save_remote(remote, {"id": s["drive_id"], "driveType": s.get("drive_type", "")},
                    source=f"rclone:{remote}", account=account)

    # Only take rclone's token if it still works, so a dead one never replaces a good one.
    rt = json.loads(s.get("token", "{}")).get("refresh_token")
    t = _token_request(cfg, grant_type="refresh_token", refresh_token=rt) if rt else {}
    logged_in = bool(cfg.accounts.get(account, {}).get("refresh_token"))
    user = token_username(t.get("access_token", ""))
    known = cfg.accounts.get(account, {}).get("username")
    if "access_token" in t and not (known and user and known.lower() != user.lower()):
        cfg.save_refresh(account, t.get("refresh_token") or rt, user)
        logged_in = True
        print(f"Imported refresh token from [{remote}] in {p} into account [{account}]")
    elif "access_token" in t:
        print(f"rclone token for [{remote}] is {user}, but account [{account}] is {known}; "
              f"kept the current login. To keep both: sharepointfiles --account <new-name> import {remote}")
    else:
        err = t.get("error", "no refresh token")
        print(f"rclone token for [{remote}] did not work ({err}); kept the current login of [{account}]."
              f"{'' if logged_in else ' Run: sharepointfiles login ' + account}")

    # rclone.conf only has the drive id; fill in name/url from Graph when logged in.
    if logged_in:
        from .graph import Graph
        try:
            d = Graph(get_token(cfg, account)).get(f"/drives/{s['drive_id']}")
        except (SystemExit, requests.RequestException) as e:
            print(f"Could not look up drive details for [{remote}]: {e}")
        else:
            cfg.save_remote(remote, d, source=f"rclone:{remote}", account=account)
