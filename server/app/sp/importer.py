"""Bringing accounts and remotes over from a sharepointfiles CLI config.yaml.

The text is read with the package's own parse_data, so a config in any shape
the CLI accepts (old single-login ones too) imports. Each account is checked
by refreshing its token with this server's read-only scopes before anything is
saved, the CLI's own "only take a token that still works" rule: a dead token
never replaces a good one. The remotes of the accounts that worked follow.
The CLI keeps working on its own afterwards: each side now refreshes its own
copy of the sign-in.
"""
from __future__ import annotations

from typing import Any

import yaml
from sharepointfiles.auth import refresh, token_username
from sharepointfiles.config import parse_data
from sharepointfiles.errors import SPFError

from app.models import ms_accounts, ms_app, sp_remotes
from app.sp.service import SharePoint

TEXT_MAX = 1_000_000


def run(sp: SharePoint, text: str, actor_id: int | None, replace_remotes: bool, user_id: int) -> dict[str, Any]:
    """The remotes become user_id's own; the accounts are the instance's."""
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise SPFError(f"That is not YAML: {str(error).splitlines()[0]}", "bad_import") from None
    data, _ = parse_data(raw)
    if not data["accounts"]:
        raise SPFError("That config has no accounts in it", "bad_import")

    store = sp.store
    secret_state = "kept"
    imported_secret = str(data["auth"].get("client_secret") or "").strip()
    if not ms_app.has_secret(store):
        if imported_secret:
            secret_state = "set"
        else:
            raise SPFError("Neither this server nor that config has the Microsoft app's client secret", "no_client_secret")
    app = sp.app(secret=ms_app.get_secret(store) or imported_secret)

    accounts: list[dict[str, Any]] = []
    working: set[str] = set()
    for name, entry in data["accounts"].items():
        name = str(name)
        result = {"name": name, "username": "", "status": "failed", "detail": ""}
        accounts.append(result)
        if not ms_accounts.valid_name(name):
            result.update(status="skipped", detail=ms_accounts.NAME_RULE)
            continue
        token = str((entry or {}).get("refresh_token") or "")
        if not token:
            result["detail"] = "no refresh token"
            continue
        reply = refresh(app, token)
        if "access_token" not in reply:
            result["detail"] = str(reply.get("error") or "refused")
            continue
        username = token_username(reply["access_token"]) or str((entry or {}).get("username") or "")
        result["username"] = username
        try:
            created = ms_accounts.save_login(store, name, reply.get("refresh_token") or token, username, actor_id, "import")
        except ms_accounts.WrongUserError as refusal:
            result.update(status="skipped", detail=str(refusal))
            continue
        sp.forget(name)
        working.add(name)
        result["status"] = "added" if created else "updated"

    if secret_state == "set" and working:
        ms_app.set_secret(store, imported_secret, actor_id)
    elif secret_state == "set":
        secret_state = "missing"

    if data["auth"].get("default_account") in working and not ms_accounts.default_name(store):
        ms_accounts.set_default(store, data["auth"]["default_account"])

    remotes: list[dict[str, Any]] = []
    default = str(data["auth"].get("default_account") or "")
    for name, entry in data["remotes"].items():
        name, entry = str(name), entry or {}
        account = str(entry.get("account") or default)
        result = {"name": name, "account": account, "status": "skipped", "detail": ""}
        remotes.append(result)
        if not sp_remotes.valid_name(name):
            result["detail"] = sp_remotes.NAME_RULE
            continue
        if not entry.get("drive_id"):
            result["detail"] = "no drive_id"
            continue
        if account not in working and ms_accounts.get_account(store, account) is None:
            result["detail"] = f"its account {account} was not imported"
            continue
        old = sp_remotes.get_remote(store, user_id, name)
        if old is not None and old.drive_id != entry["drive_id"] and not replace_remotes:
            result["detail"] = "a remote with that name already reads another drive"
            continue
        drive = {"id": entry["drive_id"], "driveType": entry.get("drive_type", ""), "name": entry.get("name", ""),
                 "webUrl": entry.get("web_url", "")}
        created = sp_remotes.save_remote(store, user_id, name, account, drive, "import", actor_id)
        result["status"] = "added" if created else "updated"

    return {"accounts": accounts, "remotes": remotes, "client_secret": secret_state}
