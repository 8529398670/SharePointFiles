"""Microsoft Graph: list drives and walk folders."""
import time

import requests

from .errors import SPFError

GRAPH = "https://graph.microsoft.com/v1.0"
WALK_SELECT = "id,name,size,folder,file,lastModifiedDateTime"


class Graph:
    """max_retries / max_wait bound how long a throttled (429) or failing (5xx) call is retried;
    None, the default, retries for as long as Graph asks. After the last retry the response's
    HTTPError is raised."""

    def __init__(self, token, max_retries=None, max_wait=None):
        self.s = requests.Session()
        self.s.headers["Authorization"] = f"Bearer {token}"
        self.max_retries, self.max_wait = max_retries, max_wait

    def get(self, url):
        url = url if url.startswith("http") else GRAPH + url
        tries = 0
        while True:
            r = self.s.get(url, timeout=60)
            if r.status_code == 429 or r.status_code >= 500:
                if self.max_retries is None or tries < self.max_retries:
                    tries += 1
                    try:
                        wait = int(r.headers.get("Retry-After", 5))
                    except ValueError:
                        wait = 5
                    time.sleep(wait if self.max_wait is None else min(wait, self.max_wait))
                    continue
            r.raise_for_status()
            return r.json()

    def pages(self, url):
        while url:
            d = self.get(url)
            yield from d.get("value", [])
            url = d.get("@odata.nextLink")

    def drives(self, host=None, site_path=None):
        if host == "me":
            return [self.get("/me/drive")]
        site = self.get(f"/sites/{host}:/{site_path.strip('/')}")
        return list(self.pages(f"/sites/{site['id']}/drives"))

    def pick_library(self, host, site_path, library=None):
        all_ds = self.drives(host, site_path)
        ds = [d for d in all_ds if d.get("name", "").lower() == library.lower()] if library else all_ds
        if len(ds) == 1:
            return ds[0]
        names = ", ".join(repr(d.get("name")) for d in all_ds)
        raise SPFError(f"{'No library named ' + repr(library) if library else 'Several libraries'}"
                       f" on {host}/{site_path}; choose one of: {names}", "ambiguous_library")

    def children(self, drive_id, item_id="root", select=WALK_SELECT):
        yield from self.pages(f"/drives/{drive_id}/items/{item_id}/children?$select={select}&$top=999")

    def walk(self, drive_id, item_id="root", prefix="", select=WALK_SELECT):
        for it in self.children(drive_id, item_id, select):
            path = f"{prefix}/{it['name']}"
            yield path, it
            if "folder" in it:
                yield from self.walk(drive_id, it["id"], path, select)
