"""Writing to SharePoint: sp_upload and sp_replace, the writable flag on
remotes, and the switches: config, everyone's, and each person's own. Graph (and the upload session's own address) are
faked; the bytes come from this server's own files, as an agent sends them."""
from __future__ import annotations

import json
import re
from dataclasses import replace
from typing import Any
from unittest import mock

import requests

from app.models import files as file_models
from app.core.db import BUCKET_SP_REMOTES
from app.models import api_keys, credentials, ms_accounts, sp_remotes, sp_writes, users
from app.tests.route_support import RoutesTestCase
from app.tests.test_sp_pptx import http_error
from sharepointfiles import upload

DRIVE, FOLDER, ITEM, OTHER_DRIVE = "b!drive", "01FOLDER", "01DECK", "b!other"
ETAG = '"{DECK},3"'


def response(status: int, body: dict | None = None) -> requests.Response:
    r = requests.Response()
    r.status_code = status
    r._content = json.dumps(body or {}).encode()
    r.headers["Content-Type"] = "application/json"
    return r


class FakeGraph:
    """Reads (get) and writes (s.request) of one drive, plus the session's
    upload address (put, delete)."""

    max_retries, max_wait = 0, 1

    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {
            FOLDER: {"id": FOLDER, "name": "Decks", "folder": {"childCount": 1},
                     "parentReference": {"driveId": DRIVE, "path": f"/drives/{DRIVE}/root:"}},
            ITEM: {"id": ITEM, "name": "Talk.pptx", "size": 3, "eTag": ETAG, "cTag": '"c:{DECK},3"', "file": {},
                   "parentReference": {"driveId": DRIVE, "path": f"/drives/{DRIVE}/root:/Decks"}},
        }
        self.written: dict[str, bytes] = {}
        self.writes: list[tuple[str, str, dict]] = []
        self.pieces: list[str] = []
        self.locked = False
        self.s = self

    def get(self, url: str) -> dict[str, Any]:
        found = re.fullmatch(r"/drives/([^/]+)/items/([^/?]+)(\?.*)?", url)
        if found and found.group(1) in (DRIVE, OTHER_DRIVE) and found.group(2) in self.items:
            item = dict(self.items[found.group(2)])
            if found.group(1) == OTHER_DRIVE:
                item["parentReference"] = {**item["parentReference"], "driveId": OTHER_DRIVE}
            return item
        raise http_error(404)

    def _saved(self, item_id: str, name: str, data: bytes, created: bool) -> dict[str, Any]:
        self.written[name] = data
        item = {"id": item_id, "name": name, "size": len(data), "eTag": f'"{{{item_id}}},{len(self.written)+3}"',
                "cTag": '"c:new"', "file": {}, "parentReference": {"driveId": DRIVE, "path": f"/drives/{DRIVE}/root:/Decks"}}
        self.items[item_id] = item
        return item

    def request(self, method: str, url: str, timeout: int, data: bytes = b"", json: dict | None = None,
                headers: dict | None = None) -> requests.Response:
        headers = headers or {}
        self.writes.append((method, url, headers))
        if self.locked:
            return response(423)
        new = re.search(r"/items/(\w+):/([^:]+):/content\?@microsoft.graph.conflictBehavior=(\w+)$", url)
        if method == "PUT" and new:
            name = requests.utils.unquote(new.group(2))
            if name in [i["name"] for i in self.items.values()] and new.group(3) == "fail":
                return response(409, {"error": {"code": "nameAlreadyExists"}})
            return response(201, self._saved("01NEW", name, data, True))
        same = re.search(r"/items/(\w+)/content$", url)
        if method == "PUT" and same:
            if headers.get("If-Match") not in (None, self.items[same.group(1)]["eTag"]):
                return response(412)
            return response(200, self._saved(same.group(1), self.items[same.group(1)]["name"], data, False))
        if method == "POST" and url.endswith("/createUploadSession"):
            target = re.search(r"/items/(\w+)(?::/([^:]+):)?/createUploadSession$", url)
            if target.group(2) is None and headers.get("If-Match") not in (None, self.items[target.group(1)]["eTag"]):
                return response(412)
            self.session = (target.group(1), requests.utils.unquote(target.group(2)) if target.group(2) else None, bytearray())
            return response(200, {"uploadUrl": "https://upload.example/session?tempauth=x"})
        return response(400)

    # The upload session's own address: requests.put / requests.delete.
    def put(self, url: str, data: bytes, timeout: int, headers: dict) -> requests.Response:
        self.pieces.append(headers["Content-Range"])
        start, end, total = map(int, re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", headers["Content-Range"]).groups())
        item_id, name, buffer = self.session
        assert start == len(buffer) and end - start + 1 == len(data)
        buffer += data
        if len(buffer) < total:
            return response(202, {"nextExpectedRanges": [f"{len(buffer)}-"]})
        if name is None:
            return response(200, self._saved(item_id, self.items[item_id]["name"], bytes(buffer), False))
        return response(201, self._saved("01BIG", name, bytes(buffer), True))

    def delete(self, url: str, timeout: int) -> requests.Response:
        return response(204)


class SharePointWriteTest(RoutesTestCase):
    def setUp(self) -> None:
        super().setUp()
        cfg = self.holder.get()
        self.set_config(sharepoint=replace(cfg.sharepoint, write_enabled=True))
        ms_accounts.save_login(self.store, "school", "refresh", "me@school.edu", None, "import")
        sp_remotes.save_remote(self.store, self.owner.id, "Lab", "school", {"id": DRIVE, "name": "Documents", "webUrl": "https://contoso.sharepoint.com/sites/Lab/Shared%20Documents"}, "test", None)
        self.graph = FakeGraph()
        sharepoint = self.app.state.sharepoints.for_store(self.store)
        sharepoint.graph = lambda name: self.graph
        self.write_accounts: list[str] = []
        sharepoint.write_graph = lambda name: self.write_accounts.append(name) or self.graph
        patcher = mock.patch("sharepointfiles.upload.requests", self.graph)
        patcher.start()
        self.addCleanup(patcher.stop)
        # Both switches on: the tests below the first few are about the writes.
        sp_writes.set_global(self.store, True, self.owner.id)
        sp_writes.set_user(self.store, self.owner.id, True, self.owner.id)

    def stored(self, data: bytes, name: str = "Talk.pptx") -> str:
        """One of the key owner's files on this server, finished."""
        cfg = self.holder.get()
        file = file_models.create_file(self.store, cfg, self.owner.id, name, "", len(data))
        for index in range(file.chunks):
            piece = data[index * file_models.CHUNK_BYTES:(index + 1) * file_models.CHUNK_BYTES]
            file_models.write_chunk(self.store, cfg, file_models.get_file(self.store, file.id), index, piece)
        file_models.finish_file(self.store, cfg, file_models.get_file(self.store, file.id))
        return file.id

    def writable(self, name: str = "Lab", on: bool = True) -> tuple[int, Any]:
        cookie = self.owner_cookie
        return self.call("POST", f"/api/admin/sp/remotes/{name}/writable", cookie=cookie,
                         body={"writable": on, "csrf_token": self.csrf(cookie)})

    def upload(self, **body: Any) -> tuple[int, Any]:
        return self.call("POST", "/api/sp/upload", key=self.user_key, body=body)

    def replace(self, **body: Any) -> tuple[int, Any]:
        return self.call("POST", "/api/sp/replace", key=self.user_key, body=body)

    def test_a_remote_is_read_only_until_an_admin_session_says_otherwise(self) -> None:
        file_id = self.stored(b"abc")
        status, body = self.upload(file_id=file_id, drive_id=DRIVE, item_id=FOLDER, name="New.pptx")
        self.assertEqual(status, 403, body)
        self.assertIn("read-only", body["error"])
        self.assertEqual(self.graph.writes, [])

        # An admin key may not flip it: only a browser session.
        status, _ = self.call("POST", "/api/admin/sp/remotes/Lab/writable", key=self.admin_key, body={"writable": True})
        self.assertIn(status, (401, 403))
        status, body = self.writable()
        self.assertEqual((status, body["writable"]), (200, True), body)
        status, listed = self.call("GET", "/api/sp/remotes", key=self.user_key)
        self.assertEqual([r["writable"] for r in listed["remotes"]], [True])

        # Adding it again under the same name makes it read-only again.
        sp_remotes.save_remote(self.store, self.owner.id, "Lab", "school", {"id": DRIVE}, "test", None)
        self.assertFalse(sp_remotes.get_remote(self.store, self.owner.id, "Lab").writable)

    def test_remotes_belong_to_one_person(self) -> None:
        self.writable()
        other_key, _ = api_keys.issue_api_key(self.store, self.user.id, "other", users.ROLE_USER, 3600)
        sp_writes.set_user(self.store, self.user.id, True, self.owner.id)

        # Another person neither sees the owner's remote nor reads or writes through it.
        status, listed = self.call("GET", "/api/sp/remotes", key=other_key)
        self.assertEqual((status, listed["remotes"]), (200, []), listed)
        status, body = self.call("GET", "/api/sp/item?target=Lab", key=other_key)
        self.assertEqual(status, 404, body)
        file_id = file_models.create_file(self.store, self.holder.get(), self.user.id, "x.pptx", "", 1).id
        status, body = self.call("POST", "/api/sp/upload", key=other_key, body={"file_id": file_id, "drive_id": DRIVE, "item_id": FOLDER, "name": "x.pptx"})
        self.assertIn(status, (403, 409), body)
        self.assertEqual(self.graph.writes, [])

        # Nor may they list someone else's; an admin may.
        status, _ = self.call("GET", f"/api/sp/remotes?user_id={self.owner.id}", key=other_key)
        self.assertEqual(status, 403)
        status, listed = self.call("GET", f"/api/sp/remotes?user_id={self.owner.id}", key=self.admin_key)
        self.assertEqual([(r["name"], r["user_id"]) for r in listed["remotes"]], [("Lab", self.owner.id)])

        # The same name can be theirs too, for another drive, untouched by the owner's.
        sp_remotes.save_remote(self.store, self.user.id, "Lab", "school", {"id": "b!other"}, "test", None)
        self.assertEqual(sp_remotes.get_remote(self.store, self.user.id, "Lab").drive_id, "b!other")
        self.assertTrue(sp_remotes.get_remote(self.store, self.owner.id, "Lab").writable)

        # Deleting the account takes its remotes with it.
        credentials.delete_user(self.store, self.user.id, None)
        self.assertEqual([r.user_id for r in sp_remotes.all_remotes(self.store)], [self.owner.id])

    def test_unowned_remotes_are_assigned(self) -> None:
        self.store.put(BUCKET_SP_REMOTES, "Old", {"name": "Old", "account": "school", "drive_id": "b!old", "deleted_at": None})
        self.store.put(BUCKET_SP_REMOTES, "Lab", {"name": "Lab", "account": "school", "drive_id": "b!x", "deleted_at": None})
        self.assertEqual(sp_remotes.list_remotes(self.store, self.user.id), [])
        moved, skipped = sp_remotes.assign_unowned(self.store, self.owner.id)
        self.assertEqual((moved, skipped), (["Old"], ["Lab"]))
        self.assertEqual(sp_remotes.get_remote(self.store, self.owner.id, "Old").drive_id, "b!old")
        self.assertIsNone(self.store.get(BUCKET_SP_REMOTES, "Old"))
        self.assertIsNotNone(self.store.get(BUCKET_SP_REMOTES, "Lab"))

    def test_upload_a_new_file(self) -> None:
        self.writable()
        file_id = self.stored(b"hello deck")
        status, body = self.upload(file_id=file_id, drive_id=DRIVE, item_id=FOLDER, name="New.pptx")
        self.assertEqual(status, 200, body)
        self.assertEqual((body["name"], body["path"], body["size"], body["account"]), ("New.pptx", "/Decks/New.pptx", 10, "school"))
        self.assertEqual(self.graph.written["New.pptx"], b"hello deck")
        self.assertEqual(self.write_accounts, ["school"])

        # The name is taken now: fail by default, rename on request. Never overwritten.
        status, body = self.upload(file_id=file_id, drive_id=DRIVE, item_id=FOLDER, name="New.pptx")
        self.assertEqual(status, 409, body)
        self.assertIn("already exists", body["error"])
        status, body = self.upload(file_id=file_id, drive_id=DRIVE, item_id=FOLDER, name="New.pptx", conflict="rename")
        self.assertEqual(status, 200, body)
        self.assertIn("conflictBehavior=rename", self.graph.writes[-1][1])

    def test_upload_defaults_to_the_files_name_and_checks_it(self) -> None:
        self.writable()
        status, body = self.upload(file_id=self.stored(b"x", "Plan.docx"), drive_id=DRIVE, item_id=FOLDER)
        self.assertEqual((status, body.get("name")), (200, "Plan.docx"), body)
        status, body = self.upload(file_id=self.stored(b"x"), drive_id=DRIVE, item_id=FOLDER, name="a:b.pptx")
        self.assertEqual(status, 400, body)
        self.assertIn("not allow", body["error"])

    def test_upload_refuses_a_file_target_and_someone_elses_file(self) -> None:
        self.writable()
        status, body = self.upload(file_id=self.stored(b"x"), drive_id=DRIVE, item_id=ITEM)
        self.assertEqual(status, 400, body)
        self.assertIn("sp_replace", body["error"])
        cfg = self.holder.get()
        theirs = file_models.create_file(self.store, cfg, self.user.id, "T.pptx", "", 1)
        status, body = self.upload(file_id=theirs.id, drive_id=DRIVE, item_id=FOLDER)
        self.assertEqual(status, 404, body)

    def test_a_drive_without_a_writable_remote_is_refused(self) -> None:
        self.writable()
        status, body = self.upload(file_id=self.stored(b"x"), drive_id=OTHER_DRIVE, item_id=FOLDER)
        self.assertEqual(status, 403, body)

    def test_large_files_go_through_an_upload_session(self) -> None:
        self.writable()
        data = bytes(range(256)) * 5000  # 1.28 MB
        with mock.patch.object(upload, "SIMPLE_MAX", 100_000), mock.patch.object(upload, "SESSION_PIECE", 327_680):
            status, body = self.upload(file_id=self.stored(data, "Big.pptx"), drive_id=DRIVE, item_id=FOLDER)
        self.assertEqual(status, 200, body)
        self.assertEqual(self.graph.written["Big.pptx"], data)
        self.assertEqual(self.graph.pieces[0], f"bytes 0-327679/{len(data)}")
        self.assertEqual(len(self.graph.pieces), 4)

    def test_replace_needs_the_current_etag(self) -> None:
        self.writable()
        file_id = self.stored(b"new content")
        status, body = self.replace(file_id=file_id, drive_id=DRIVE, item_id=ITEM, if_match='"{DECK},2"')
        self.assertEqual(status, 409, body)
        self.assertIn("changed", body["error"])
        self.assertNotIn("Talk.pptx", self.graph.written)

        status, body = self.replace(file_id=file_id, drive_id=DRIVE, item_id=ITEM, if_match=ETAG)
        self.assertEqual(status, 200, body)
        self.assertEqual((body["name"], body["size"]), ("Talk.pptx", 11))
        self.assertEqual(self.graph.written["Talk.pptx"], b"new content")
        self.assertEqual(self.graph.writes[-1][2]["If-Match"], ETAG)

        status, body = self.replace(file_id=file_id, drive_id=DRIVE, item_id=ITEM)
        self.assertEqual(status, 400, body)

    def test_replace_refuses_a_folder_and_a_locked_file(self) -> None:
        self.writable()
        file_id = self.stored(b"x")
        status, body = self.replace(file_id=file_id, drive_id=DRIVE, item_id=FOLDER, if_match=ETAG)
        self.assertEqual(status, 400, body)
        self.graph.locked = True
        status, body = self.replace(file_id=file_id, drive_id=DRIVE, item_id=ITEM, if_match=ETAG)
        self.assertEqual(status, 409, body)
        self.assertIn("locked", body["error"])

    def test_large_replace_sends_if_match_with_the_session(self) -> None:
        self.writable()
        data = b"z" * 400_000
        with mock.patch.object(upload, "SIMPLE_MAX", 100_000), mock.patch.object(upload, "SESSION_PIECE", 327_680):
            status, body = self.replace(file_id=self.stored(data), drive_id=DRIVE, item_id=ITEM, if_match='"{DECK},1"')
            self.assertEqual(status, 409, body)
            status, body = self.replace(file_id=self.stored(data), drive_id=DRIVE, item_id=ITEM, if_match=ETAG)
        self.assertEqual(status, 200, body)
        self.assertEqual(self.graph.written["Talk.pptx"], data)

    def test_switched_off_it_is_not_there(self) -> None:
        self.writable()
        cfg = self.holder.get()
        self.set_config(sharepoint=replace(cfg.sharepoint, write_enabled=False))
        status, _ = self.upload(file_id=self.stored(b"x"), drive_id=DRIVE, item_id=FOLDER)
        self.assertEqual(status, 404)
        status, tools = self.call("POST", "/mcp", key=self.user_key, body={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        names = [t["name"] for t in tools["result"]["tools"]]
        self.assertNotIn("sp_upload", names)
        self.set_config(sharepoint=replace(cfg.sharepoint, write_enabled=True))
        status, tools = self.call("POST", "/mcp", key=self.user_key, body={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        names = [t["name"] for t in tools["result"]["tools"]]
        self.assertIn("sp_upload", names)
        self.assertIn("sp_replace", names)

    def test_writes_need_the_switch_for_everyone_and_your_own(self) -> None:
        self.writable()
        file_id = self.stored(b"abc")
        # Everyone's switch off: refused before Graph is asked anything.
        sp_writes.set_global(self.store, False, None)
        status, body = self.upload(file_id=file_id, drive_id=DRIVE, item_id=FOLDER, name="A.pptx")
        self.assertEqual(status, 403, body)
        self.assertIn("for everyone", body["error"])
        self.assertEqual(self.graph.writes, [])

        # Only an admin's browser session turns it on: not a key, not a user.
        status, _ = self.call("POST", "/api/admin/sp/writes", key=self.admin_key, body={"on": True})
        self.assertIn(status, (401, 403))
        status, _ = self.call("POST", "/api/admin/sp/writes", cookie=self.user_cookie,
                              body={"on": True, "csrf_token": self.csrf(self.user_cookie)})
        self.assertEqual(status, 403)
        status, body = self.call("POST", "/api/admin/sp/writes", cookie=self.owner_cookie,
                                 body={"on": True, "csrf_token": self.csrf(self.owner_cookie)})
        self.assertEqual((status, body["on"]), (200, True), body)
        status, body = self.call("GET", "/api/admin/sp/app", key=self.admin_key)
        self.assertTrue(body["writes_on"])

        # Your own switch off: refused, and a key cannot turn it back on.
        sp_writes.set_user(self.store, self.owner.id, False, None)
        status, body = self.upload(file_id=file_id, drive_id=DRIVE, item_id=FOLDER, name="A.pptx")
        self.assertEqual(status, 403, body)
        self.assertIn("Account screen", body["error"])
        status, _ = self.call("POST", "/api/account/sp-writes", key=self.user_key, body={"on": True})
        self.assertIn(status, (401, 403))
        status, me = self.call("GET", "/api/me", key=self.user_key)
        self.assertEqual((me["sp_write_enabled"], me["sp_writes_global"], me["sp_writes"]), (True, True, False))

        status, body = self.call("POST", "/api/account/sp-writes", cookie=self.owner_cookie,
                                 body={"on": True, "csrf_token": self.csrf(self.owner_cookie)})
        self.assertEqual((status, body["sp_writes"]), (200, True), body)
        status, body = self.upload(file_id=file_id, drive_id=DRIVE, item_id=FOLDER, name="A.pptx")
        self.assertEqual(status, 200, body)

    def test_an_admin_switches_someone_elses_writes_off_but_never_on(self) -> None:
        cookie = self.user_cookie
        status, body = self.call("POST", "/api/account/sp-writes", cookie=cookie,
                                 body={"on": True, "csrf_token": self.csrf(cookie)})
        self.assertEqual(status, 200, body)
        status, listed = self.call("GET", "/api/admin/users", key=self.admin_key)
        self.assertEqual({u["id"]: u["sp_writes"] for u in listed["users"]}[self.user.id], True)

        status, body = self.call("POST", f"/api/admin/users/{self.user.id}/sp-writes-off", key=self.admin_key)
        self.assertEqual(status, 200, body)
        self.assertFalse(users.get_user(self.store, self.user.id).sp_writes)

        # Only the owner does it to another admin, and nobody to the owner.
        other = self.session(self.admin.id)
        status, _ = self.call("POST", f"/api/admin/users/{self.owner.id}/sp-writes-off", cookie=other,
                              body={"csrf_token": self.csrf(other)})
        self.assertEqual(status, 403)
        self.assertTrue(users.get_user(self.store, self.owner.id).sp_writes)

    def test_the_switches_are_not_there_while_config_says_no(self) -> None:
        cfg = self.holder.get()
        self.set_config(sharepoint=replace(cfg.sharepoint, write_enabled=False))
        for path in ("/api/account/sp-writes", "/api/admin/sp/writes"):
            status, _ = self.call("POST", path, cookie=self.owner_cookie,
                                  body={"on": True, "csrf_token": self.csrf(self.owner_cookie)})
            self.assertEqual(status, 404, path)
        status, me = self.call("GET", "/api/me", key=self.user_key)
        self.assertFalse(me["sp_write_enabled"])
