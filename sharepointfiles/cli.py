"""usage: sharepointfiles [--config PATH] <command>     (default config: ./config/config.yaml)

  sharepointfiles login                                   # browser login, saves token
  sharepointfiles import <rclone-remote>                  # copy remote (and live token) from rclone.conf
  sharepointfiles remote add <name> me                    # your OneDrive (drive_type business)
  sharepointfiles remote add <name> <host> <site-path> [library]   # one SharePoint library
  sharepointfiles remote add <name> drive <drive_id>      # any drive by id
  sharepointfiles remote rm <name>
  sharepointfiles remotes                                 # list saved remotes
  sharepointfiles ls <remote> [.pptx]                     # walk a saved remote
  sharepointfiles ls me [.pptx]                           # your OneDrive
  sharepointfiles ls wright.sharepoint.com sites/SusukiLab [.pptx]   # every library on a site
  sharepointfiles pptx <drive_id> <item_id>               # slide text, partial range reads
"""
import sys

from .auth import get_token, import_rclone, login
from .config import DEFAULT_PATH, Config
from .graph import Graph
from .pptx import slide_texts


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    path = DEFAULT_PATH
    if a[:1] == ["--config"]:
        if len(a) < 2:
            sys.exit(__doc__)
        path, a = a[1], a[2:]
    if not a:
        sys.exit(__doc__)
    cfg = Config(path)

    if a[0] == "login":
        login(cfg)
    elif a[0] == "import" and len(a) == 2:
        import_rclone(cfg, a[1])
    elif a[0] == "remotes":
        for name, r in cfg.remotes.items():
            print(f"{name:24} {r.get('drive_type', ''):16} {r.get('name', ''):24} {r.get('web_url', '')}")
    elif a[0] == "remote" and len(a) == 3 and a[1] == "rm":
        cfg.remove_remote(a[2])
    elif a[0] == "remote" and len(a) >= 4 and a[1] == "add":
        name, where = a[2], a[3:]
        if name == "me":
            sys.exit('"me" is reserved; pick another remote name')
        g = Graph(get_token(cfg))
        if where[0] == "me" and len(where) == 1:
            d = g.get("/me/drive")
        elif where[0] == "drive" and len(where) == 2:
            d = g.get(f"/drives/{where[1]}")
        elif len(where) in (2, 3):
            d = g.pick_library(*where)
        else:
            sys.exit(__doc__)
        cfg.save_remote(name, d, source=" ".join(where))
    elif a[0] == "ls" and len(a) >= 2:
        if a[1] == "me":
            g = Graph(get_token(cfg))
            drives, ext = g.drives("me"), a[2:3]
        elif a[1] in cfg.remotes:
            g = Graph(get_token(cfg))
            drives, ext = [g.get(f"/drives/{cfg.get_remote(a[1])['drive_id']}")], a[2:3]
        elif len(a) >= 3 and not a[2].startswith("."):
            g = Graph(get_token(cfg))
            drives, ext = g.drives(a[1], a[2]), a[3:4]
        else:
            cfg.get_remote(a[1])  # exits with "no remote named"
        ext = ext[0].lower() if ext else ""
        for d in drives:
            print(f"== {d.get('name', 'OneDrive')}  drive_id={d['id']}")
            for path, it in g.walk(d["id"]):
                if "file" in it and it["name"].lower().endswith(ext):
                    print(f"{it['size']:>12}  {it['lastModifiedDateTime']}  {it['id']}  {path}")
    elif a[0] == "pptx" and len(a) == 3:
        g = Graph(get_token(cfg))
        for name, paras in slide_texts(g, a[1], a[2]):
            print(f"--- {name}")
            print("\n".join(paras))
    else:
        sys.exit(__doc__)
