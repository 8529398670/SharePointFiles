"""Moving an account (account_transfer, account_move) with this app's own
parts: the Microsoft client secret, the Microsoft accounts, a person's remotes
and the write switch are instance credentials or admin grants, so none of them
travels. What the normal account delete already removes (the person's remotes)
still goes when the account moved away, and nobody else's remotes are touched."""
from __future__ import annotations

import io
import json
import tarfile
from typing import Any

from app.core import db
from app.models import ms_accounts, ms_app, sp_remotes, sp_writes, transfer, user_data, users  # noqa: F401
from app.tests.route_support import RoutesTestCase

OWN_PARTS = ["microsoft_app_secret", "sharepoint_remotes", "sharepoint_writes", "microsoft_accounts"]
DRIVE = {"id": "b!drive", "name": "Documents", "webUrl": "https://contoso.sharepoint.com/sites/Lab/Shared%20Documents"}


def unpack(bundle: bytes) -> dict[str, bytes]:
    """An export's entries by path."""
    found: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(bundle), mode="r:gz") as tar:
        for member in tar:
            stream = tar.extractfile(member)
            found[member.name] = stream.read() if stream is not None else b""
    return found


class SharePointTransfer(RoutesTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.alice = users.create_user(self.store, "Alice", users.ROLE_USER)
        self.bob = users.create_user(self.store, "Bob", users.ROLE_USER)
        ms_accounts.save_login(self.store, "school", "refresh-token", "me@school.test", None, "test")
        sp_remotes.save_remote(self.store, self.alice.id, "Lab", "school", DRIVE, "test", None)
        sp_remotes.save_remote(self.store, self.bob.id, "Lab", "school", DRIVE, "test", None)
        sp_writes.set_user(self.store, self.alice.id, True, None)
        self.target_instance, self.target, _ = self.second_instance("Target")

    def post(self, path: str, body: dict[str, Any]) -> tuple[int, Any]:
        cookie = self.control_cookie
        return self.call("POST", path, cookie=cookie, body={**body, "csrf_token": self.csrf(cookie)})

    def remotes(self, store: Any, user_id: int) -> list[str]:
        return sorted(each.name for each in sp_remotes.list_remotes(store, user_id))

    def test_the_parts_stay_behind_and_are_named_as_such(self) -> None:
        registered = {part.name: part for part in user_data.all_parts()}
        for name in OWN_PARTS:
            self.assertIn(name, registered)
            self.assertIsNone(registered[name].export, name)
            self.assertIsNone(registered[name].import_, name)
        for name in OWN_PARTS:
            self.assertTrue(registered[name].not_copied, name)
            self.assertEqual(registered[name].not_transferred(), registered[name].not_copied)

    def test_an_export_carries_no_microsoft_part(self) -> None:
        response = self.client.post(
            f"/api/admin/users/{self.alice.id}/export",
            headers={"content-type": "application/json", "cookie": self.owner_cookie},
            content=json.dumps({"csrf_token": self.csrf(self.owner_cookie)}),
        )
        self.assertEqual(response.status_code, 200, response.text)
        entries = unpack(response.content)
        self.assertEqual(response.headers["content-type"], transfer.MEDIA_TYPE)
        self.assertEqual([path for path in entries if any(name in path for name in OWN_PARTS)], [])
        manifest = json.loads(entries["manifest.json"])
        self.assertEqual([each["name"] for each in manifest["parts"] if each["name"] in OWN_PARTS], [])
        self.assertNotIn(b"b!drive", b"".join(entries.values()))

    def test_a_move_leaves_the_source_remotes_deleted_and_the_target_without_any(self) -> None:
        status, reply = self.post(
            f"/api/owner/instances/{self.iid}/users/{self.alice.id}/move", {"to_iid": self.target_instance.iid},
        )
        self.assertEqual(status, 200, reply)
        self.assertTrue(reply["source_deleted"])
        self.assertEqual([each["name"] for each in reply["parts"] if each["name"] in OWN_PARTS], [])
        self.assertEqual(sorted(each["name"] for each in reply["not_transferred"] if each["name"] in OWN_PARTS), sorted(OWN_PARTS))
        self.assertEqual(self.remotes(self.target, reply["user_id"]), [])
        self.assertFalse(users.get_user(self.target, reply["user_id"]).sp_writes)
        # Gone from the source with the account, and no remote is left without an owner.
        self.assertIsNone(users.get_user(self.store, self.alice.id))
        self.assertEqual(self.remotes(self.store, self.alice.id), [])
        self.assertEqual([each.user_id for each in sp_remotes.all_remotes(self.store)], [self.bob.id])
        # Someone else's remote is untouched.
        self.assertEqual(self.remotes(self.store, self.bob.id), ["Lab"])

    def test_a_dry_run_move_changes_nothing(self) -> None:
        before = self.store.all(db.BUCKET_SP_REMOTES)
        status, reply = self.post(
            f"/api/owner/instances/{self.iid}/users/{self.alice.id}/move",
            {"to_iid": self.target_instance.iid, "dry_run": True},
        )
        self.assertEqual(status, 200, reply)
        self.assertEqual(self.store.all(db.BUCKET_SP_REMOTES), before)
        self.assertIsNotNone(users.get_user(self.store, self.alice.id))
        self.assertEqual(self.remotes(self.target, 0), [])
