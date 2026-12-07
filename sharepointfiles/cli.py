"""usage: sharepointfiles [--config PATH] [--account NAME] <command>
       (default config: ./config/config.yaml, else this project's; default account: auth.default_account)

  sharepointfiles login [account]                         # browser login for an account, saves token
  sharepointfiles accounts                                # list accounts (* = default)
  sharepointfiles account default <name>                  # set the default account
  sharepointfiles account rm <name>                       # remove an account (no remotes may use it)
  sharepointfiles import <rclone-remote>                  # copy remote (and live token) from rclone.conf
  sharepointfiles remote add <name> me                    # your OneDrive (drive_type business)
  sharepointfiles remote add <name> <host> <site-path> [library]   # one SharePoint library
  sharepointfiles remote add <name> drive <drive_id>      # any drive by id
  sharepointfiles remote rm <name>
  sharepointfiles remotes                                 # list saved remotes
  sharepointfiles ls <remote> [.pptx]                     # walk a saved remote (uses its own account)
  sharepointfiles ls me [.pptx]                           # your OneDrive
  sharepointfiles ls wright.sharepoint.com sites/SusukiLab [.pptx]   # every library on a site
  sharepointfiles pptx <drive_id> <item_id>               # slide text, partial range reads
  sharepointfiles pptx --layout <drive_id> <item_id>      # fonts, colors, positions, tables, as JSON
  sharepointfiles pptx --index <drive_id> <item_id>       # per slide id, title and hash, as JSON
  sharepointfiles docx <drive_id> <item_id>               # a Word document as Markdown
  sharepointfiles docx --json <drive_id> <item_id>        # its blocks, comments, notes, headers, as JSON
  sharepointfiles docx --outline <drive_id> <item_id>     # its headings, block ranges and hashes, as JSON
  sharepointfiles xlsx <drive_id> <item_id>               # sheets, tables and named ranges, as JSON
  sharepointfiles xlsx <drive_id> <item_id> <sheet> [range]   # a sheet's cells as a Markdown table
  sharepointfiles xlsx --json <drive_id> <item_id> <sheet> [range]   # values, formulas, notes, as JSON
  sharepointfiles download <url | remote:path> [-o FILE]  # whole file (default: its own name here)
  sharepointfiles open <url | remote:path>                # open in desktop Word/Excel/PowerPoint
  sharepointfiles open --web <url | remote:path>          # open in Office for the web (browser)

Remotes remember the account they were added with; --account picks the account for
login, import, remote add, ls me, ls <host> <site-path>, pptx, docx, xlsx and download.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

from .auth import get_token, import_rclone, login
from .config import Config
from .files import direct_url, download, resolve
from .graph import Graph
from . import docx, xlsx
from .pptx import slide_texts
from .pptx_layout import deck_index, deck_layout


# extension -> (macOS app name, Office URI scheme used elsewhere)
OFFICE_APPS = {
    **dict.fromkeys((".pptx", ".ppt", ".pptm"), ("Microsoft PowerPoint", "ms-powerpoint")),
    **dict.fromkeys((".docx", ".doc", ".docm"), ("Microsoft Word", "ms-word")),
    **dict.fromkeys((".xlsx", ".xls", ".xlsm"), ("Microsoft Excel", "ms-excel")),
}


def open_in_office(cfg, target, account=None, web=False):
    """Open a SharePoint/OneDrive file in its desktop Office app (co-authoring, AutoSave on),
    or in the browser (Office for the web) when web=True or for other file types."""
    ref = resolve(target, config=cfg, account=account)
    app = OFFICE_APPS.get(Path(ref.name).suffix.lower())
    if web or not app:
        cmd_url = ref.web_url
        cmd = {"darwin": ["open", cmd_url], "linux": ["xdg-open", cmd_url]}.get(sys.platform)
    elif sys.platform == "darwin":
        # Mac Office opens a plain https URL handed to it directly; its ms-powerpoint:ofe|u|...
        # handler collapses the // in https:// and fails.
        cmd_url = direct_url(ref)
        cmd = ["open", "-a", app[0], cmd_url]
    else:
        cmd_url = f"{app[1]}:ofe|u|{direct_url(ref)}"
        cmd = {"linux": ["xdg-open", cmd_url]}.get(sys.platform)
    print(cmd_url)
    if cmd:
        subprocess.run(cmd, check=True)
    else:
        os.startfile(cmd_url)  # Windows


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    path, account = None, None
    while a[:1] in (["--config"], ["--account"]):
        if len(a) < 2:
            sys.exit(__doc__)
        if a[0] == "--config":
            path = a[1]
        else:
            account = a[1]
        a = a[2:]
    if not a:
        sys.exit(__doc__)
    cfg = Config(path)

    def graph(acct=account):
        return Graph(get_token(cfg, acct))

    if a[0] == "login" and len(a) <= 2:
        login(cfg, (a[1] if len(a) == 2 else None) or account
              or cfg.auth.get("default_account") or "default")
    elif a[0] == "accounts":
        default = cfg.auth.get("default_account")
        for name, acc in cfg.accounts.items():
            mark = "*" if name == default else " "
            n = len(cfg.remotes_of(name))
            print(f"{mark} {name:20} {acc.get('username') or '?':36} {n} remote{'' if n == 1 else 's'}")
    elif a[0] == "account" and len(a) == 3 and a[1] == "default":
        cfg.set_default(a[2])
    elif a[0] == "account" and len(a) == 3 and a[1] == "rm":
        cfg.remove_account(a[2])
    elif a[0] == "import" and len(a) == 2:
        import_rclone(cfg, a[1], account)
    elif a[0] == "remotes":
        for name, r in cfg.remotes.items():
            print(f"{name:24} {r.get('account') or cfg.auth.get('default_account', ''):16} "
                  f"{r.get('drive_type', ''):16} {r.get('name', ''):24} {r.get('web_url', '')}")
    elif a[0] == "remote" and len(a) == 3 and a[1] == "rm":
        cfg.remove_remote(a[2])
    elif a[0] == "remote" and len(a) >= 4 and a[1] == "add":
        name, where = a[2], a[3:]
        if name == "me":
            sys.exit('"me" is reserved; pick another remote name')
        acct = cfg.account_name(account)
        g = graph(acct)
        if where[0] == "me" and len(where) == 1:
            d = g.get("/me/drive")
        elif where[0] == "drive" and len(where) == 2:
            d = g.get(f"/drives/{where[1]}")
        elif len(where) in (2, 3):
            d = g.pick_library(*where)
        else:
            sys.exit(__doc__)
        cfg.save_remote(name, d, source=" ".join(where), account=acct)
    elif a[0] == "ls" and len(a) >= 2:
        if a[1] == "me":
            g = graph()
            drives, ext = g.drives("me"), a[2:3]
        elif a[1] in cfg.remotes:
            g = graph(cfg.remote_account(a[1]))
            drives, ext = [g.get(f"/drives/{cfg.get_remote(a[1])['drive_id']}")], a[2:3]
        elif len(a) >= 3 and not a[2].startswith("."):
            g = graph()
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
        for name, paras, _ in slide_texts(graph(), a[1], a[2]):
            print(f"--- {name}")
            print("\n".join(paras))
    elif a[0] == "pptx" and len(a) == 4 and a[1] == "--layout":
        json.dump(deck_layout(graph(), a[2], a[3]), sys.stdout, indent=1, ensure_ascii=False)
        print()
    elif a[0] == "pptx" and len(a) == 4 and a[1] == "--index":
        json.dump(deck_index(graph(), a[2], a[3]), sys.stdout, indent=1, ensure_ascii=False)
        print()
    elif a[0] == "docx" and len(a) == 3:
        doc = docx.read_document(graph(), a[1], a[2])
        sys.stdout.write(docx.to_markdown(doc, doc["blocks"]))
    elif a[0] == "docx" and len(a) == 4 and a[1] in ("--json", "--outline"):
        doc = docx.read_document(graph(), a[2], a[3])
        if a[1] == "--outline":
            out = {"hash": docx.document_hash(doc["blocks"]), "sections": docx.outline(doc["blocks"])}
        else:
            out = {**doc, "blocks": [docx.public(b) for b in doc["blocks"]]}
        json.dump(out, sys.stdout, indent=1, ensure_ascii=False)
        print()
    elif a[0] == "xlsx" and len(a) == 3:
        json.dump(xlsx.read_overview(graph(), a[1], a[2]), sys.stdout, indent=1, ensure_ascii=False)
        print()
    elif a[0] == "xlsx" and len(a) in (4, 5) and a[1] != "--json":
        cells = xlsx.read_cells(graph(), a[1], a[2], sheet=a[3], cell_range=a[4] if len(a) == 5 else "",
                                max_cells=50000)
        sys.stdout.write(xlsx.to_markdown(cells))
        if cells.get("truncated"):
            print(f"(truncated: next range {cells['next_range']})", file=sys.stderr)
    elif a[0] == "xlsx" and len(a) in (5, 6) and a[1] == "--json":
        cells = xlsx.read_cells(graph(), a[2], a[3], sheet=a[4], cell_range=a[5] if len(a) == 6 else "",
                                max_cells=50000)
        json.dump(cells, sys.stdout, indent=1, ensure_ascii=False, default=str)
        print()
    elif a[0] == "download" and len(a) in (2, 4) and (len(a) == 2 or a[2] in ("-o", "--output")):
        ref = resolve(a[1], config=cfg, account=account)
        out = Path(a[3] if len(a) == 4 else Path(ref.name).name)
        out.write_bytes(download(ref))
        print(f"{out}  {ref.size} bytes  etag {ref.etag}")
    elif a[0] == "open" and len(a) == 2:
        open_in_office(cfg, a[1], account)
    elif a[0] == "open" and len(a) == 3 and a[1] == "--web":
        open_in_office(cfg, a[2], account, web=True)
    else:
        sys.exit(__doc__)
