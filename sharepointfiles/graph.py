"""Microsoft Graph: list drives and walk folders."""
import sys
import time

import requests

GRAPH = "https://graph.microsoft.com/v1.0"


class Graph:
    def __init__(self, token):
        self.s = requests.Session()
        self.s.headers["Authorization"] = f"Bearer {token}"

    def get(self, url):
        url = url if url.startswith("http") else GRAPH + url
        while True:
            r = self.s.get(url, timeout=60)
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(int(r.headers.get("Retry-After", 5)))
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
        sys.exit(f"{'No library named ' + repr(library) if library else 'Several libraries'}"
                 f" on {host}/{site_path}; choose one of: {names}")

    def walk(self, drive_id, item_id="root", prefix=""):
        sel = "$select=id,name,size,folder,file,lastModifiedDateTime&$top=999"
        for it in self.pages(f"/drives/{drive_id}/items/{item_id}/children?{sel}"):
            path = f"{prefix}/{it['name']}"
            yield path, it
            if "folder" in it:
                yield from self.walk(drive_id, it["id"], path)
