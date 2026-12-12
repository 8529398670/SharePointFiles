"""Who may write to SharePoint: the admins' switch for everyone, and each
person's own.

A write (app/routes/sp_write.py) goes out only when all of these hold:
- sharepoint.write_enabled is on in config.yaml: the owner's ceiling. While it
  is off the write routes and these switches answer 404.
- the switch for everyone here (global_on) is on. Admins set it, from a
  browser session.
- the caller's own switch (User.sp_writes) is on. Each person sets their own,
  from a browser session, so an API key or an MCP client cannot turn writing on
  for itself. An admin may switch someone's off, never on.
- the destination is a remote an admin marked writable (sp_remotes).
- the caller is a user or an admin (a viewer's writes stop at ViewOnly).

Every switch starts off: read-only is the default.
"""
from __future__ import annotations

from typing import Any

from app.core.db import BUCKET_META, BUCKET_USERS, Store
from app.models import to_iso, utc_now
from app.models.user_data import register_user_data_not_copied

META_KEY = "sp_writes"


def global_on(store: Store) -> bool:
    return bool((store.get(BUCKET_META, META_KEY) or {}).get("on", False))


def set_global(store: Store, on: bool, actor_id: int | None) -> None:
    store.put(BUCKET_META, META_KEY, {"on": on, "set_by": actor_id, "set_at": to_iso(utc_now())})


def set_user(store: Store, user_id: int, on: bool, actor_id: int | None) -> bool:
    """Switch one account's writes on or off. False when there is no such account."""
    def mutate(record: dict[str, Any]) -> None:
        record["sp_writes"] = on
        record["sp_writes_by"] = actor_id
        record["sp_writes_at"] = to_iso(utc_now())

    return store.update_value(BUCKET_USERS, user_id, mutate) is not None


# Each person switches their own SharePoint writes on, from their own browser
# session, and nobody else may: so the switch is never carried to another account.
register_user_data_not_copied("sharepoint_writes", "each person turns their own SharePoint writes on; never copied or mirrored")
