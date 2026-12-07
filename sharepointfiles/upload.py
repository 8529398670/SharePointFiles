"""Writing a file's content to a drive: a new file into a folder, or new content for an existing one.

Up to SIMPLE_MAX bytes go in one PUT. Anything larger goes through an upload session, in pieces
of SESSION_PIECE bytes, so neither side holds the whole file in memory: `chunks` may be any
iterable of bytes (a file read piece by piece), and is re-cut to the size Graph wants.

Replacing sends If-Match, so content changed by someone else since it was read is never
overwritten. Refusals are SPFError with a reason a caller can branch on:
  file_changed   the If-Match did not match (Graph's 412)
  file_locked    the file is checked out or open for editing elsewhere (423)
  name_exists    a new file's name is taken and conflict was "fail" (409)
  bad_name       a name SharePoint would refuse
Anything else from Graph is the requests.HTTPError it raised.
"""
import time
from urllib.parse import quote

import requests

from .errors import SPFError
from .graph import GRAPH

# Graph's limit for a single PUT is 250 MB, but it advises sessions above 4 MB.
SIMPLE_MAX = 4 * 1024 * 1024
# A session's pieces must be multiples of 320 KiB (and at most 60 MiB): 10 MiB.
SESSION_PIECE = 320 * 1024 * 32
CONFLICTS = ("fail", "rename", "replace")
# What SharePoint and OneDrive refuse in a name.
BAD_CHARACTERS = set('"*:<>?/\\|')
NAME_MAX = 255


def check_name(name):
    """The name, or SPFError(bad_name) for one SharePoint would refuse."""
    if not name or name != name.strip() or name in (".", ".."):
        raise SPFError(f"{name!r} is not a usable file name", "bad_name")
    if len(name.encode()) > NAME_MAX:
        raise SPFError("a file name must be at most 255 bytes", "bad_name")
    bad = sorted(BAD_CHARACTERS & set(name))
    if bad or any(ord(c) < 32 for c in name):
        shown = " ".join(bad) if bad else "control characters"
        raise SPFError(f"{name!r} has characters SharePoint does not allow in a name: {shown}", "bad_name")
    if name.endswith("."):
        raise SPFError(f"{name!r} ends with a dot, which SharePoint does not allow", "bad_name")
    return name


def _refusal(response, what):
    """A Graph answer that says no, as SPFError; None when it is some other error."""
    status = response.status_code
    if status == 412:
        return SPFError(f"{what} changed on SharePoint since that version was read; read it again and "
                        f"send the new etag", "file_changed")
    if status == 423:
        return SPFError(f"{what} is locked on SharePoint (checked out, or open for editing elsewhere)",
                        "file_locked")
    if status == 409:
        return SPFError(f"{what} already exists there", "name_exists")
    return None


def _retry(graph, response, tries):
    """Whether to send again after this answer (throttled or failing), having waited as asked."""
    if response.status_code != 429 and response.status_code < 500:
        return False
    if graph.max_retries is not None and tries >= graph.max_retries:
        return False
    try:
        wait = int(response.headers.get("Retry-After", 5))
    except ValueError:
        wait = 5
    time.sleep(wait if graph.max_wait is None else min(wait, graph.max_wait))
    return True


def _send(graph, method, url, what, **kwargs):
    """One request with Graph's retry rules (429 and 5xx), then the refusals above."""
    tries = 0
    while True:
        r = graph.s.request(method, url, timeout=300, **kwargs)
        if _retry(graph, r, tries):
            tries += 1
            continue
        refused = _refusal(r, what)
        if refused is not None:
            raise refused
        r.raise_for_status()
        return r


def _pieces(chunks, size):
    """chunks re-cut into SESSION_PIECE pieces; the last may be shorter. Checks the total."""
    buffer = bytearray()
    sent = 0
    for chunk in chunks:
        buffer += chunk
        while len(buffer) >= SESSION_PIECE:
            piece = bytes(buffer[:SESSION_PIECE])
            del buffer[:SESSION_PIECE]
            sent += len(piece)
            yield piece
    if buffer:
        sent += len(buffer)
        yield bytes(buffer)
    if sent != size:
        raise SPFError(f"the content was {sent} bytes, not the {size} expected", "bad_size")


def _whole(chunks, size):
    data = b"".join(chunks)
    if len(data) != size:
        raise SPFError(f"the content was {len(data)} bytes, not the {size} expected", "bad_size")
    return data


def _session(graph, create_url, headers, conflict, chunks, size, what):
    body = {"item": {"@microsoft.graph.conflictBehavior": conflict}}
    session = _send(graph, "POST", create_url, what, json=body, headers=headers).json()
    upload_url = session["uploadUrl"]
    offset = 0
    try:
        for piece in _pieces(chunks, size):
            end = offset + len(piece) - 1
            tries = 0
            while True:
                # The upload address carries its own credential: no Authorization header.
                r = requests.put(upload_url, data=piece, timeout=300, headers={
                    "Content-Length": str(len(piece)), "Content-Range": f"bytes {offset}-{end}/{size}"})
                if not _retry(graph, r, tries):
                    break
                tries += 1
            refused = _refusal(r, what)
            if refused is not None:
                raise refused
            r.raise_for_status()
            offset = end + 1
            if r.status_code in (200, 201):
                return r.json()
    except BaseException:
        try:
            requests.delete(upload_url, timeout=30)
        except requests.RequestException:
            pass
        raise
    raise SPFError("the upload session ended without Graph saying the file was saved", "graph_error")


def create(graph, drive_id, parent_id, name, chunks, size, conflict="fail"):
    """A new file called name in the folder parent_id. conflict says what happens when the name
    is taken: fail (SPFError name_exists), rename (Graph picks "name 1.ext"), or replace.
    Returns the new driveItem."""
    check_name(name)
    if conflict not in CONFLICTS:
        raise ValueError(f"conflict must be one of {CONFLICTS}")
    base = f"{GRAPH}/drives/{quote(drive_id, safe='!')}/items/{quote(parent_id, safe='!')}:/{quote(name, safe='')}:"
    if size <= SIMPLE_MAX:
        r = _send(graph, "PUT", f"{base}/content?@microsoft.graph.conflictBehavior={conflict}", name,
                  data=_whole(chunks, size), headers={"Content-Type": "application/octet-stream"})
        return r.json()
    return _session(graph, f"{base}/createUploadSession", {}, conflict, chunks, size, name)


def replace(graph, drive_id, item_id, chunks, size, if_match=None, what="the file"):
    """New content for an existing file. With if_match (its eTag or cTag), a file changed since
    is refused (SPFError file_changed) instead of overwritten. Returns the updated driveItem."""
    base = f"{GRAPH}/drives/{quote(drive_id, safe='!')}/items/{quote(item_id, safe='!')}"
    headers = {"If-Match": if_match} if if_match else {}
    if size <= SIMPLE_MAX:
        r = _send(graph, "PUT", f"{base}/content", what, data=_whole(chunks, size),
                  headers={"Content-Type": "application/octet-stream", **headers})
        return r.json()
    return _session(graph, f"{base}/createUploadSession", headers, "replace", chunks, size, what)
