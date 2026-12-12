"""The Microsoft app's client secret. The rest of the app (client id, tenant,
scopes) is in config.yaml's sharepoint section; the secret is a credential, so
it is kept here, encrypted with every other record, and never handed back out.
"""
from __future__ import annotations

from app.core.db import BUCKET_META, Store
from app.models import to_iso, utc_now
from app.models.user_data import register_user_data_not_copied

META_KEY = "sp_client_secret"
SECRET_MAX = 512


def get_secret(store: Store) -> str:
    record = store.get(BUCKET_META, META_KEY)
    return (record or {}).get("client_secret", "")


def has_secret(store: Store) -> bool:
    return bool(get_secret(store))


def set_secret(store: Store, secret: str, actor_id: int | None) -> None:
    store.put(BUCKET_META, META_KEY, {"client_secret": secret.strip(), "set_at": to_iso(utc_now()), "set_by": actor_id})


# The client secret is a credential of the instance: never copied or mirrored.
register_user_data_not_copied("microsoft_app_secret", "the instance's Microsoft client secret; never copied or mirrored")
