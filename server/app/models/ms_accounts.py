"""Microsoft accounts: a name, the Microsoft user it signed in as, and its
refresh token. The CLI's config.yaml `accounts:` section, kept here instead.

A refresh token rotates on most refreshes, so it is only ever changed through
update_value (app/sp/tokens.py). An account a live remote uses cannot be
deleted, the same rule as `sharepointfiles account rm`. A deleted account can
be put back for RESTORE_WINDOW, then the purge removes it with its token.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.core.db import BUCKET_META, BUCKET_MS_ACCOUNTS, BUCKET_SP_REMOTES, Store
from app.models import deleted_long_ago, mark_deleted, to_iso, unmark_deleted, utc_now
from app.models.user_data import register_user_data_not_copied

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")
NAME_RULE = "an account name is 1-40 letters, digits, dots, dashes or underscores, starting with a letter or digit"
META_DEFAULT_KEY = "sp_default_account"


class AccountError(Exception):
    """A rule saying no. The message is safe to show."""


class WrongUserError(AccountError):
    def __init__(self, name: str, known: str, got: str) -> None:
        super().__init__(f"Microsoft account {name} is {known}, but this sign-in is {got}; use another account name")


class InUseError(AccountError):
    def __init__(self, name: str, remotes: list[str]) -> None:
        super().__init__(f"Microsoft account {name} is used by remotes {', '.join(remotes)}; delete those first")


@dataclass
class Account:
    name: str
    username: str
    refresh_token: str
    created_at: str | None
    added_by: int | None
    source: str
    last_ok_at: str | None
    last_error: str

    @classmethod
    def of(cls, record: dict[str, Any]) -> Account:
        return cls(
            name=record["name"], username=record.get("username", ""), refresh_token=record.get("refresh_token", ""),
            created_at=record.get("created_at"), added_by=record.get("added_by"), source=record.get("source", ""),
            last_ok_at=record.get("last_ok_at"), last_error=record.get("last_error", ""),
        )


def valid_name(name: str) -> bool:
    return bool(NAME_PATTERN.match(name or ""))


def _live(record: dict[str, Any] | None) -> bool:
    return record is not None and record.get("deleted_at") is None


def get_account(store: Store, name: str) -> Account | None:
    record = store.get(BUCKET_MS_ACCOUNTS, name)
    return Account.of(record) if _live(record) else None


def list_accounts(store: Store) -> list[Account]:
    return sorted((Account.of(r) for _, r in store.all(BUCKET_MS_ACCOUNTS) if _live(r)), key=lambda a: a.name.lower())


def default_name(store: Store) -> str:
    """The default account: the one set, if it is still there, else the only
    one, else ""."""
    accounts = list_accounts(store)
    names = [a.name for a in accounts]
    chosen = (store.get(BUCKET_META, META_DEFAULT_KEY) or {}).get("name", "")
    if chosen in names:
        return chosen
    return names[0] if len(names) == 1 else ""


def set_default(store: Store, name: str) -> bool:
    if get_account(store, name) is None:
        return False
    store.put(BUCKET_META, META_DEFAULT_KEY, {"name": name})
    return True


def save_login(store: Store, name: str, refresh_token: str, username: str, actor_id: int | None, source: str) -> bool:
    """Add an account, or give an existing one a new refresh token. Refuses a
    sign-in as a different Microsoft user than the account already is
    (WrongUserError). Returns whether the account is new. The first account
    becomes the default."""
    now = to_iso(utc_now())
    with store.transaction() as tx:
        record = tx.get(BUCKET_MS_ACCOUNTS, name)
        created = not _live(record)
        if not created:
            known = record.get("username", "")
            if known and username and known.lower() != username.lower():
                raise WrongUserError(name, known, username)
            record["refresh_token"] = refresh_token
            record["username"] = username or known
            record["last_ok_at"], record["last_error"] = now, ""
        else:
            record = {
                "name": name, "username": username, "refresh_token": refresh_token, "created_at": now,
                "added_by": actor_id, "source": source, "last_ok_at": now, "last_error": "", "deleted_at": None,
            }
        tx.put(BUCKET_MS_ACCOUNTS, name, record)
        if not (tx.get(BUCKET_META, META_DEFAULT_KEY) or {}).get("name"):
            tx.put(BUCKET_META, META_DEFAULT_KEY, {"name": name})
    return created


def store_refresh(store: Store, name: str, refresh_token: str, username: str) -> None:
    """After a refresh: the rotated token (when one was issued), the user name
    when it was not known yet, and that it worked."""

    def mutate(record: dict[str, Any]) -> None:
        if refresh_token:
            record["refresh_token"] = refresh_token
        if username and not record.get("username"):
            record["username"] = username
        record["last_ok_at"], record["last_error"] = to_iso(utc_now()), ""

    store.update_value(BUCKET_MS_ACCOUNTS, name, mutate)


def record_error(store: Store, name: str, message: str) -> None:
    def mutate(record: dict[str, Any]) -> None:
        record["last_error"] = message[:300]
        record["last_error_at"] = to_iso(utc_now())

    store.update_value(BUCKET_MS_ACCOUNTS, name, mutate)


def remotes_using(store: Store, name: str) -> list[str]:
    return sorted(r["name"] for _, r in store.all(BUCKET_SP_REMOTES) if _live(r) and r.get("account") == name)


def delete_account(store: Store, name: str, actor_id: int | None) -> bool:
    """Soft-delete; False when there is no such live account. InUseError while
    a live remote uses it."""
    with store.transaction() as tx:
        record = tx.get(BUCKET_MS_ACCOUNTS, name)
        if not _live(record):
            return False
        used = sorted(r["name"] for _, r in tx.all(BUCKET_SP_REMOTES) if _live(r) and r.get("account") == name)
        if used:
            raise InUseError(name, used)
        mark_deleted(record, actor_id)
        tx.put(BUCKET_MS_ACCOUNTS, name, record)
    return True


def restore_account(store: Store, name: str, actor_id: int, owner_id: int | None) -> bool:
    """Put back a deleted account (RestoreError when it may not be). Only
    admins reach this, so actor_is_admin is always true."""
    return store.update_value(BUCKET_MS_ACCOUNTS, name, lambda r: unmark_deleted(r, actor_id, True, owner_id)) is not None


def purge(store: Store) -> int:
    return store.delete_where(BUCKET_MS_ACCOUNTS, lambda _key, record: deleted_long_ago(record))


# Microsoft sign-ins are credentials (refresh tokens): never copied to another
# account and never mirrored. They belong to the instance, not to a person.
register_user_data_not_copied("microsoft_accounts", "sign-in credentials of this instance; never copied or mirrored")
