"""Signing a Microsoft account in on the server itself, without the CLI.

The Microsoft app (rclone's) only sends a sign-in back to
http://localhost:53682/, which on the admin's computer is a page that does not
load. That is fine: the address it lands on carries the code. The admin pastes
it back, and the server checks its state and trades the code for a refresh
token. A started sign-in is kept in memory for ten minutes, so a restart means
starting again. Pending sign-ins belong to one instance's SharePoint
(sp.pending), so one instance can never finish another's.
"""
from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from sharepointfiles.auth import authorize_url, exchange_code, redirect_uri, token_username
from sharepointfiles.errors import SPFError

from app.models import ms_accounts
from app.sp.service import SharePoint

PENDING_SECONDS = 600
PENDING_MAX = 50


@dataclass
class _Pending:
    name: str
    actor_id: int | None
    expires: float


_lock = threading.Lock()


def start(sp: SharePoint, name: str, actor_id: int | None) -> str:
    """The Microsoft address the admin opens."""
    # With writing on, the sign-in asks for the write scopes, so its consent
    # covers them; every read still asks only for the read-only ones.
    app = sp.app(write=sp.settings.get().sharepoint.write_enabled)
    state = secrets.token_urlsafe(24)
    now = time.time()
    with _lock:
        for old in [s for s, p in sp.pending.items() if p.expires < now]:
            del sp.pending[old]
        if len(sp.pending) >= PENDING_MAX:
            raise SPFError("Too many sign-ins started; finish or wait for one", "busy")
        sp.pending[state] = _Pending(name, actor_id, now + PENDING_SECONDS)
    return authorize_url(app, redirect_uri(sp.settings.get().sharepoint.redirect_port), state)


def finish(sp: SharePoint, pasted: str) -> tuple[str, str, bool]:
    """(account name, Microsoft user, whether new) from the pasted address."""
    text = pasted.strip()
    query = urlsplit(text).query if "://" in text else text.lstrip("?")
    got = {k: v[0] for k, v in parse_qs(query).items()}
    if "error" in got:
        raise SPFError(f"Microsoft refused the sign-in: {got.get('error_description') or got['error']}", "bad_signin")
    if "code" not in got or "state" not in got:
        raise SPFError("Paste the whole address the browser ended on: it starts http://localhost and has code= in it", "bad_signin")
    with _lock:
        pending = sp.pending.pop(got["state"], None)
    if pending is None or pending.expires < time.time():
        raise SPFError("That sign-in is not one started here, or it is more than ten minutes old: start again", "bad_signin")
    app = sp.app(write=sp.settings.get().sharepoint.write_enabled)
    reply = exchange_code(app, got["code"], redirect_uri(sp.settings.get().sharepoint.redirect_port))
    if "refresh_token" not in reply:
        raise SPFError(f"Microsoft did not give a sign-in: {reply.get('error_description') or reply.get('error')}", "bad_signin")
    username = token_username(reply.get("access_token", ""))
    created = ms_accounts.save_login(sp.store, pending.name, reply["refresh_token"], username, pending.actor_id, "sign-in")
    sp.forget(pending.name)
    return pending.name, username, created
