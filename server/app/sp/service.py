"""Microsoft sign-ins for the accounts this server holds, and Graph clients
made from them.

One SharePoint serves one instance (its own database, so its own accounts,
tokens and listing cache); SharePoints hands out the right one for a request's
store. Nothing here is shared between instances.

Access tokens live only in memory, one per account (and a second, with the
write scopes, for an account that has written), reused until five minutes
before they expire, so a burst of requests costs one refresh rather than one
each. Refreshing is serialised per account: refresh tokens rotate, and two
refreshes racing would each save a token while only one stays the newest.
A rotated refresh token is saved at once (ms_accounts.store_refresh).

All of it is synchronous (requests and SQLite) and runs in worker threads:
plain-function route handlers, and the keepalive job.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sharepointfiles.auth import MSApp, refresh, token_username
from sharepointfiles.errors import SPFError
from sharepointfiles.graph import Graph

from app.core.config_live import Holder
from app.core import webhooks as core_webhooks
from app.core.db import Store
from app.models import ms_accounts, ms_app
from app.models import webhooks as webhook_models

# Reuse an access token until this long before it expires.
EARLY_SECONDS = 300


@dataclass
class _Cached:
    token: str
    expires: float


class SharePoint:
    def __init__(self, store: Store, settings: Holder) -> None:
        self.store, self.settings = store, settings
        # By (account name, whether it carries the write scopes).
        self._tokens: dict[tuple[str, bool], _Cached] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()
        # Called with (account name, message) when a refresh token is refused;
        # main.py points it at the webhook outbox.
        self.on_failure: Callable[[str, str], None] = lambda _name, _message: None
        # Recursive listings, kept briefly so their pages come from one walk.
        self.walks: dict[tuple, tuple[float, Any]] = {}
        self.walks_lock = threading.Lock()
        # Microsoft sign-ins started and not yet finished (app/sp/signin.py), by state.
        self.pending: dict[str, Any] = {}

    # --- the Microsoft app -------------------------------------------------

    def app(self, secret: str = "", write: bool = False) -> MSApp:
        """The app with the read-only scopes, or with write the write scopes."""
        cfg = self.settings.get().sharepoint
        secret = secret or ms_app.get_secret(self.store)
        if not secret:
            raise SPFError("The Microsoft app's client secret is not set yet: import a sharepointfiles "
                           "config.yaml, or set it on the Microsoft accounts screen", "no_client_secret")
        return MSApp(cfg.client_id, secret, cfg.tenant, cfg.write_scopes if write else cfg.scopes)

    # --- tokens --------------------------------------------------------------

    def _lock(self, name: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(name, threading.Lock())

    def forget(self, name: str) -> None:
        """Drop the cached access tokens, after the account changed or went."""
        self._tokens.pop((name, False), None)
        self._tokens.pop((name, True), None)

    def access_token(self, name: str, force: bool = False, write: bool = False) -> str:
        """A token with the read-only scopes, or with write the write scopes.
        A write token that is refused leaves the account's state alone: its
        sign-in may well still read, and lack only the consent to write."""
        with self._lock(name):
            cached = self._tokens.get((name, write))
            if cached and not force and cached.expires > time.time():
                return cached.token
            account = ms_accounts.get_account(self.store, name)
            if account is None:
                raise SPFError(f"No Microsoft account named {name}", "no_account")
            reply = refresh(self.app(write=write), account.refresh_token)
            if "access_token" not in reply and write:
                detail = str(reply.get("error_description") or reply.get("error") or "")
                raise SPFError(f"Microsoft would not let account {name} write ({reply.get('error', 'error')}: "
                               f"{detail.splitlines()[0] if detail else 'no reason given'}). Sign it in again on the "
                               f"Microsoft accounts screen while sharepoint.write_enabled is on, so the sign-in asks "
                               f"for write access", "no_write_access")
            if "access_token" not in reply:
                message = (f"The Microsoft sign-in of account {name} no longer works "
                           f"({reply.get('error', 'error')}): import it again, or sign in again on the "
                           f"Microsoft accounts screen")
                detail = str(reply.get("error_description") or reply.get("error") or "")
                ms_accounts.record_error(self.store, name, detail.splitlines()[0] if detail else message)
                self._tokens.pop((name, False), None)
                self.on_failure(name, detail)
                raise SPFError(message, "refresh_failed")
            username = "" if account.username else token_username(reply["access_token"])
            rotated = reply.get("refresh_token")
            ms_accounts.store_refresh(self.store, name, rotated if rotated and rotated != account.refresh_token else "", username)
            lifetime = int(reply.get("expires_in") or 3600)
            self._tokens[(name, write)] = _Cached(reply["access_token"], time.time() + max(60, lifetime - EARLY_SECONDS))
            return reply["access_token"]

    def graph(self, name: str) -> Graph:
        cfg = self.settings.get().sharepoint
        return Graph(self.access_token(name), max_retries=cfg.graph_max_retries, max_wait=cfg.graph_max_wait_seconds)

    def write_graph(self, name: str) -> Graph:
        """A Graph client whose token carries the write scopes. Only the write
        routes ask for one, and only while sharepoint.write_enabled is on."""
        cfg = self.settings.get().sharepoint
        return Graph(self.access_token(name, write=True), max_retries=cfg.graph_max_retries, max_wait=cfg.graph_max_wait_seconds)

    def account_name(self, name: str = "") -> str:
        """The account given, else the default one."""
        if name:
            return name
        chosen = ms_accounts.default_name(self.store)
        if not chosen:
            if not ms_accounts.list_accounts(self.store):
                raise SPFError("No Microsoft accounts yet: an admin adds one on the Microsoft accounts screen", "no_account")
            raise SPFError("Several Microsoft accounts and no default: pass account", "no_default_account")
        return chosen

    # --- the keepalive job ---------------------------------------------------

    def keepalive(self) -> tuple[str, str]:
        """Refresh every account, so none goes 90 days unused and expires.
        A job: (note, error)."""
        names = [a.name for a in ms_accounts.list_accounts(self.store)]
        failed = []
        for name in names:
            try:
                self.access_token(name, force=True)
            except SPFError as refusal:
                failed.append(f"{name}: {refusal.reason}")
        ok = len(names) - len(failed)
        return f"{ok} of {len(names)} Microsoft accounts refreshed", "; ".join(failed)


class SharePoints:
    """One SharePoint per database, made when first asked for and keyed by the
    database's scope (its instance id, or "c" for control.db), so a token, a
    lock or a cached listing is never seen from another instance."""

    def __init__(self, settings: Holder, dispatcher: core_webhooks.Dispatcher | None = None) -> None:
        self.settings, self.dispatcher = settings, dispatcher
        self._by_scope: dict[str, SharePoint] = {}
        self._guard = threading.Lock()

    def for_store(self, store: Store) -> SharePoint:
        with self._guard:
            found = self._by_scope.get(store.scope)
            if found is None:
                found = SharePoint(store, self.settings)
                if self.dispatcher is not None:
                    found.on_failure = lambda name, _detail, s=found: self.dispatcher.emit(
                        s.store, webhook_models.EVENT_MS_ACCOUNT_FAILED, {"account": name})
                self._by_scope[store.scope] = found
            # The database may have been opened again (a restore): use the live handle.
            found.store = store
            return found
