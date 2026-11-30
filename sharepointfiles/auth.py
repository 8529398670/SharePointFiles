"""OAuth against rclone's built-in OneDrive app: browser login, token refresh, rclone import.

Each named account in the config has its own refresh token.

The functions taking an MSApp touch no config file, so other programs (the server) can use
them with accounts they store themselves; the ones taking a Config are the CLI's."""
import base64
import configparser
import http.server
import json
import secrets
import urllib.parse
import webbrowser
from dataclasses import dataclass

import requests

from .errors import SPFError


@dataclass(frozen=True)
class MSApp:
    """The Microsoft (Entra) app a login goes through, and the scopes it asks for."""
    client_id: str
    client_secret: str
    tenant: str = "common"
    scopes: str = "offline_access"

    @property
    def base(self):
        return f"https://login.microsoftonline.com/{self.tenant}/oauth2/v2.0"


def redirect_uri(port):
    return f"http://localhost:{port}/"


def token_request(app, **form):
    """POST to the token endpoint. Returns Microsoft's JSON reply, error or not."""
    r = requests.post(f"{app.base}/token", data={
        "client_id": app.client_id, "client_secret": app.client_secret,
        "scope": app.scopes, **form,
    }, timeout=60)
    try:
        return r.json()
    except ValueError:
        return {"error": f"HTTP {r.status_code}", "error_description": r.text[:200]}


def refresh(app, refresh_token):
    """Trade a refresh token for {access_token, refresh_token?, expires_in, ...} or {error, ...}."""
    return token_request(app, grant_type="refresh_token", refresh_token=refresh_token)


def authorize_url(app, redirect, state, prompt="select_account"):
    return f"{app.base}/authorize?" + urllib.parse.urlencode({
        "client_id": app.client_id, "response_type": "code", "redirect_uri": redirect,
        "scope": app.scopes, "state": state, "prompt": prompt,
    })


def exchange_code(app, code, redirect):
    return token_request(app, grant_type="authorization_code", code=code, redirect_uri=redirect)


def _redirect(cfg):
    return redirect_uri(cfg.auth["redirect_port"])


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
        raise SPFError(f"Account [{account}] is {known}, but this login is {username}. "
                       f"Use another account name, e.g.: sharepointfiles login <new-name>", "wrong_user")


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

    app = cfg.ms_app()  # fails before opening the browser if the client secret is missing
    srv = http.server.HTTPServer(("localhost", int(cfg.auth["redirect_port"])), H)
    url = authorize_url(app, _redirect(cfg), state)
    print("Opening browser. If it does not open, go to:\n" + url)
    webbrowser.open(url)
    while "code" not in got and "error" not in got:
        srv.handle_request()
    srv.server_close()
    if got.get("state") != state or "code" not in got:
        raise RuntimeError(got)

    t = exchange_code(app, got["code"], _redirect(cfg))
    if "refresh_token" not in t:
        raise RuntimeError(t)
    user = token_username(t.get("access_token", ""))
    _check_user(cfg, account, user)
    cfg.save_refresh(account, t["refresh_token"], user)
    print(f"Saved login for account [{account}]{' (' + user + ')' if user else ''} to {cfg.path}")


def get_token(cfg, account=None):
    account, a = cfg.account(account)
    old_rt = a["refresh_token"]
    t = refresh(cfg.ms_app(), old_rt)
    if "access_token" not in t:
        raise SPFError(f"Refresh failed for account [{account}], run: sharepointfiles login {account}\n"
                       f"{t.get('error_description', t)}", "refresh_failed")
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
        raise SPFError(f"No [{remote}] in {p}", "no_remote")
    s = c[remote]
    if s.get("type") != "onedrive" or not s.get("drive_id"):
        raise SPFError(f"[{remote}] is not a onedrive remote with a drive_id", "invalid_remote")
    account = account or cfg.auth.get("default_account") or "default"
    cfg.save_remote(remote, {"id": s["drive_id"], "driveType": s.get("drive_type", "")},
                    source=f"rclone:{remote}", account=account)

    # Only take rclone's token if it still works, so a dead one never replaces a good one.
    rt = json.loads(s.get("token", "{}")).get("refresh_token")
    t = refresh(cfg.ms_app(), rt) if rt else {}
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
