"""What the SharePoint routes share: the running SharePoint service, and the
one mapping from the package's refusals (SPFError.reason) to an answer.
Not a route module: nothing here is mounted.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager

import requests
import app.sp  # noqa: F401  (first: puts the sharepointfiles package on the path)
from sharepointfiles.errors import SPFError
from starlette.requests import Request

from app.models import RestoreError, ms_accounts, sp_remotes, users
from app.core.security import actor_from
from app.routes.helpers import Refused, get_store, restore_refusal
from app.sp.service import SharePoint

NOT_FOUND = {"no_account", "no_remote", "not_found"}
CONFLICT = {"refresh_failed", "no_client_secret", "wrong_user", "account_in_use", "busy",
            "file_changed", "file_locked", "name_exists", "no_write_access"}
THROTTLED = {"throttled"}


def scrub(text: str) -> str:
    """Words safe to log or answer: every address loses its query, where a
    pre-authenticated download address (sp_download_url) keeps its credential."""
    return re.sub(r"(https?://[^\s?'\"]+)\?[^\s'\"]*", r"\1?…", text)


def get_sharepoint(request: Request) -> SharePoint:
    """The SharePoint service of the instance this request is bound to."""
    return request.app.state.sharepoints.for_store(get_store(request))


def caller_id(request: Request) -> int:
    """Whose remotes this request reads through: the signed-in account (through
    a view link, the account it shows)."""
    return actor_from(request).user.id


def remote_owner(request: Request, user_id: int) -> int:
    """Whose remotes a request means: user_id when given, else the caller's
    own. Only an admin may name someone else, and only an account that exists."""
    caller = caller_id(request)
    if not user_id or user_id == caller:
        return caller
    if not actor_from(request).is_admin:
        raise Refused(403, "only an admin may see or change another person's remotes")
    if users.get_user(get_store(request), user_id) is None:
        raise Refused(404, "no such user")
    return user_id


def refusal(error: SPFError) -> Refused:
    if error.reason in NOT_FOUND:
        return Refused(404, error.message)
    if error.reason in CONFLICT:
        return Refused(409, error.message)
    if error.reason in THROTTLED:
        return Refused(429, error.message)
    if error.reason == "graph_error":
        return Refused.internal(error.message)
    return Refused(400, error.message)


@contextmanager
def sp_errors() -> Iterator[None]:
    """Every SharePoint call goes through this: a package refusal becomes its
    status, a model's rule a 409 (or the restore answers), and a network
    failure reaching Microsoft a 500 whose cause is in the log."""
    try:
        yield
    except SPFError as error:
        raise refusal(error) from None
    except RestoreError as error:
        raise restore_refusal(error) from None
    except (ms_accounts.AccountError, sp_remotes.RemoteError) as error:
        raise Refused(409, str(error)) from None
    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else 0
        if status in (401, 403, 404):
            raise Refused(404, "not found, or this Microsoft account may not open it") from None
        if status == 429 or status >= 500:
            # Throttled, or busy past the retries: worth trying again, and an
            # agent should be told so rather than "internal error".
            raise Refused(429, f"SharePoint is busy (it answered {status}); try again in a minute") from None
        print(f"[sharepoint] Microsoft answered {status}: {scrub(str(error))}", flush=True)
        raise Refused.internal(f"Microsoft answered {status}: {scrub(str(error))}") from None
    except requests.RequestException as error:
        print(f"[sharepoint] reaching Microsoft failed: {scrub(repr(error))}", flush=True)
        raise Refused.internal(f"reaching Microsoft failed: {scrub(str(error))}") from None
