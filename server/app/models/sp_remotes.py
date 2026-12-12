"""Remotes: a name for one drive (a SharePoint library or a OneDrive) and the
Microsoft account that reads it. The CLI's config.yaml `remotes:` section,
kept here instead, with the same fields.

A remote is read-only until an admin marks it writable (set_writable), and
only a writable remote's drive takes uploads (sharepoint.write_enabled). Adding
a remote again under the same name, by hand or by an import, makes it
read-only again: a write permission never follows a name to another drive.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.core.db import BUCKET_MS_ACCOUNTS, BUCKET_SP_REMOTES, Store
from app.models import deleted_long_ago, mark_deleted, to_iso, unmark_deleted, utc_now
from app.models.user_data import register_user_data_not_copied

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,59}$")
NAME_RULE = "a remote name is 1-60 letters, digits, dots, dashes or underscores, starting with a letter or digit, and not \"me\""


class RemoteError(Exception):
    """A rule saying no. The message is safe to show."""


@dataclass
class Remote:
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
            name=record["name"], account=record.get("account", ""), drive_type=record.get("drive_type", ""),
            drive_id=record["drive_id"], drive_name=record.get("drive_name", ""), web_url=record.get("web_url", ""),
            source=record.get("source", ""), created_at=record.get("created_at"),
            writable=bool(record.get("writable", False)),
        )


def valid_name(name: str) -> bool:
    return bool(NAME_PATTERN.match(name or "")) and name.lower() != "me"


def _live(record: dict[str, Any] | None) -> bool:
    return record is not None and record.get("deleted_at") is None


def get_remote(store: Store, name: str) -> Remote | None:
    record = store.get(BUCKET_SP_REMOTES, name)
    return Remote.of(record) if _live(record) else None


def list_remotes(store: Store) -> list[Remote]:
    return sorted((Remote.of(r) for _, r in store.all(BUCKET_SP_REMOTES) if _live(r)), key=lambda r: r.name.lower())


def by_name(store: Store) -> dict[str, dict[str, Any]]:
    """{name: {web_url, ...}}: the shape sharepointfiles.files.match_remote takes."""
    return {r.name: {"web_url": r.web_url, "drive_id": r.drive_id, "account": r.account} for r in list_remotes(store)}


def save_remote(store: Store, name: str, account: str, drive: dict[str, Any], source: str, actor_id: int | None) -> bool:
    """Add or replace a remote from a Graph drive resource. The account must
    be a live one. Returns whether the name is new."""
    with store.transaction() as tx:
        acct = tx.get(BUCKET_MS_ACCOUNTS, account)
        if not _live(acct):
            raise RemoteError(f"no Microsoft account named {account}")
        old = tx.get(BUCKET_SP_REMOTES, name)
        tx.put(BUCKET_SP_REMOTES, name, {
            "name": name, "account": account, "drive_type": drive.get("driveType", ""), "drive_id": drive["id"],
            "drive_name": drive.get("name", ""), "web_url": drive.get("webUrl", ""), "source": source,
            "created_at": to_iso(utc_now()), "added_by": actor_id, "deleted_at": None, "writable": False,
        })
    return not _live(old)


def set_writable(store: Store, name: str, writable: bool, actor_id: int | None) -> bool:
    """Mark a live remote writable or read-only. False when there is none."""
    def mutate(record: dict[str, Any]) -> None:
        if record.get("deleted_at") is not None:
            raise RemoteError("gone")
        record["writable"] = writable
        record["writable_by"] = actor_id
        record["writable_at"] = to_iso(utc_now())

    try:
        return store.update_value(BUCKET_SP_REMOTES, name, mutate) is not None
    except RemoteError:
        return False


def writable_for(store: Store, drive_id: str) -> Remote | None:
    """The writable remote whose drive this is, if any: what lets a write in."""
    for remote in list_remotes(store):
        if remote.writable and remote.drive_id == drive_id:
            return remote
    return None


def delete_remote(store: Store, name: str, actor_id: int | None) -> bool:
    def mutate(record: dict[str, Any]) -> None:
        if record.get("deleted_at") is not None:
            raise RemoteError("gone")
        mark_deleted(record, actor_id)

    try:
        return store.update_value(BUCKET_SP_REMOTES, name, mutate) is not None
    except RemoteError:
        return False


def restore_remote(store: Store, name: str, actor_id: int, owner_id: int | None) -> bool:
    """Put back a deleted remote (RestoreError when it may not be), refusing
    while its account is gone (RemoteError)."""
    with store.transaction() as tx:
        record = tx.get(BUCKET_SP_REMOTES, name)
        if record is None:
            return False
        unmark_deleted(record, actor_id, True, owner_id)
        if not _live(tx.get(BUCKET_MS_ACCOUNTS, record.get("account", ""))):
            raise RemoteError(f"its Microsoft account {record.get('account')} is gone; put that back first")
        tx.put(BUCKET_SP_REMOTES, name, record)
    return True


def purge(store: Store) -> int:
    return store.delete_where(BUCKET_SP_REMOTES, lambda _key, record: deleted_long_ago(record))


# Remotes name a drive and the Microsoft account that reads it. They belong to
# the instance, not to a person, and carry the write permission an admin gave.
register_user_data_not_copied("sharepoint_remotes", "set up by an admin for the whole instance, tied to its Microsoft sign-ins; never copied or mirrored")
