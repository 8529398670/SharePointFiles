"""Remotes: a name for one drive (a SharePoint library or a OneDrive) and the
Microsoft account that reads it. The CLI's config.yaml `remotes:` section,
kept here instead, with the same fields.

Each remote belongs to one person: it is stored under "<user_id>:<name>", so
two people may each have a remote of the same name, and a person reads, lists
and writes through their own remotes only. The Microsoft accounts they read
through stay the instance's (ms_accounts). Remotes made before they had an
owner are stored under their bare name with no user_id; they are seen by
nobody until assign_unowned gives them one (manage sp-remotes-assign).

A remote is read-only until an admin marks it writable (set_writable), and
only a writable remote's drive takes uploads (sharepoint.write_enabled). Adding
a remote again under the same name, by hand or by an import, makes it
read-only again: a write permission never follows a name to another drive.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.core.db import BUCKET_MS_ACCOUNTS, BUCKET_SP_REMOTES, Store, Transaction
from app.models import deleted_long_ago, mark_deleted, to_iso, unmark_deleted, utc_now
from app.models.user_data import register_user_data_not_copied

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,59}$")
NAME_RULE = "a remote name is 1-60 letters, digits, dots, dashes or underscores, starting with a letter or digit, and not \"me\""


class RemoteError(Exception):
    """A rule saying no. The message is safe to show."""


@dataclass
class Remote:
    user_id: int
    name: str
    account: str
    drive_type: str
    drive_id: str
    drive_name: str
    web_url: str
    source: str
    created_at: str | None
    writable: bool = False

    @classmethod
    def of(cls, record: dict[str, Any]) -> Remote:
        return cls(
            user_id=int(record.get("user_id") or 0), name=record["name"], account=record.get("account", ""), drive_type=record.get("drive_type", ""),
            drive_id=record["drive_id"], drive_name=record.get("drive_name", ""), web_url=record.get("web_url", ""),
            source=record.get("source", ""), created_at=record.get("created_at"),
            writable=bool(record.get("writable", False)),
        )


def valid_name(name: str) -> bool:
    return bool(NAME_PATTERN.match(name or "")) and name.lower() != "me"


def _live(record: dict[str, Any] | None) -> bool:
    return record is not None and record.get("deleted_at") is None


def key(user_id: int, name: str) -> str:
    """Where a person's remote is stored. A name never holds a colon."""
    return f"{user_id}:{name}"


def _owned(record: dict[str, Any] | None) -> bool:
    return _live(record) and bool(record.get("user_id"))


def get_remote(store: Store, user_id: int, name: str) -> Remote | None:
    record = store.get(BUCKET_SP_REMOTES, key(user_id, name))
    return Remote.of(record) if _owned(record) else None


def list_remotes(store: Store, user_id: int) -> list[Remote]:
    """One person's remotes, by name."""
    return sorted((Remote.of(r) for _, r in store.all(BUCKET_SP_REMOTES) if _owned(r) and r["user_id"] == user_id),
                  key=lambda r: r.name.lower())


def all_remotes(store: Store) -> list[Remote]:
    """Everyone's live remotes, unowned ones (user_id 0) included, by owner then name."""
    return sorted((Remote.of(r) for _, r in store.all(BUCKET_SP_REMOTES) if _live(r)),
                  key=lambda r: (r.user_id, r.name.lower()))


def by_name(store: Store, user_id: int) -> dict[str, dict[str, Any]]:
    """{name: {web_url, ...}} of one person's remotes: the shape
    sharepointfiles.files.match_remote takes."""
    return {r.name: {"web_url": r.web_url, "drive_id": r.drive_id, "account": r.account} for r in list_remotes(store, user_id)}


def save_remote(store: Store, user_id: int, name: str, account: str, drive: dict[str, Any], source: str, actor_id: int | None) -> bool:
    """Add or replace one person's remote from a Graph drive resource. The
    account must be a live one. Returns whether the name is new to them."""
    if user_id < 1:
        raise RemoteError("a remote needs an owner")
    with store.transaction() as tx:
        acct = tx.get(BUCKET_MS_ACCOUNTS, account)
        if not _live(acct):
            raise RemoteError(f"no Microsoft account named {account}")
        old = tx.get(BUCKET_SP_REMOTES, key(user_id, name))
        tx.put(BUCKET_SP_REMOTES, key(user_id, name), {
            "user_id": user_id, "name": name, "account": account, "drive_type": drive.get("driveType", ""),
            "drive_id": drive["id"], "drive_name": drive.get("name", ""), "web_url": drive.get("webUrl", ""),
            "source": source, "created_at": to_iso(utc_now()), "added_by": actor_id, "deleted_at": None,
            "writable": False,
        })
    return not _live(old)


def set_writable(store: Store, user_id: int, name: str, writable: bool, actor_id: int | None) -> bool:
    """Mark a live remote writable or read-only. False when there is none."""
    def mutate(record: dict[str, Any]) -> None:
        if record.get("deleted_at") is not None:
            raise RemoteError("gone")
        record["writable"] = writable
        record["writable_by"] = actor_id
        record["writable_at"] = to_iso(utc_now())

    try:
        return store.update_value(BUCKET_SP_REMOTES, key(user_id, name), mutate) is not None
    except RemoteError:
        return False


def writable_for(store: Store, user_id: int, drive_id: str) -> Remote | None:
    """The person's own writable remote whose drive this is, if any: what lets
    their write in."""
    for remote in list_remotes(store, user_id):
        if remote.writable and remote.drive_id == drive_id:
            return remote
    return None


def delete_remote(store: Store, user_id: int, name: str, actor_id: int | None) -> bool:
    def mutate(record: dict[str, Any]) -> None:
        if record.get("deleted_at") is not None:
            raise RemoteError("gone")
        mark_deleted(record, actor_id)

    try:
        return store.update_value(BUCKET_SP_REMOTES, key(user_id, name), mutate) is not None
    except RemoteError:
        return False


def restore_remote(store: Store, user_id: int, name: str, actor_id: int, owner_id: int | None) -> bool:
    """Put back a deleted remote (RestoreError when it may not be), refusing
    while its account is gone (RemoteError)."""
    with store.transaction() as tx:
        record = tx.get(BUCKET_SP_REMOTES, key(user_id, name))
        if record is None:
            return False
        unmark_deleted(record, actor_id, True, owner_id)
        if not _live(tx.get(BUCKET_MS_ACCOUNTS, record.get("account", ""))):
            raise RemoteError(f"its Microsoft account {record.get('account')} is gone; put that back first")
        tx.put(BUCKET_SP_REMOTES, key(user_id, name), record)
    return True


def delete_for_user_tx(tx: Transaction, user_id: int) -> int:
    """Remove every remote of an account being deleted."""
    return tx.delete_where(BUCKET_SP_REMOTES, lambda _key, record: record.get("user_id") == user_id)


def assign_unowned(store: Store, user_id: int) -> tuple[list[str], list[str]]:
    """Give every live remote that has no owner (from before remotes were
    per person) to user_id. Returns (moved, skipped): a name the person
    already has a live remote of is skipped and left as it was."""
    moved: list[str] = []
    skipped: list[str] = []
    with store.transaction() as tx:
        for old_key, record in tx.all(BUCKET_SP_REMOTES):
            if record.get("user_id") or not _live(record):
                continue
            new_key = key(user_id, record["name"])
            if _live(tx.get(BUCKET_SP_REMOTES, new_key)):
                skipped.append(record["name"])
                continue
            record["user_id"] = user_id
            tx.put(BUCKET_SP_REMOTES, new_key, record)
            tx.delete(BUCKET_SP_REMOTES, old_key)
            moved.append(record["name"])
    return sorted(moved, key=str.lower), sorted(skipped, key=str.lower)


def purge(store: Store) -> int:
    return store.delete_where(BUCKET_SP_REMOTES, lambda _key, record: deleted_long_ago(record))


# Remotes name a drive and the Microsoft account that reads it. Each belongs to
# one person, but carries the write permission an admin gave that person and
# reads through the instance's Microsoft sign-ins, so it is not handed on.
register_user_data_not_copied("sharepoint_remotes", "given to one person by an admin, with that person's write permission, reading through the instance's Microsoft sign-ins; never copied or mirrored")
