# SharePointFiles

Walk SharePoint and OneDrive libraries from Python and read `.pptx`, `.docx` and
`.xlsx` files without downloading them, rclone-style.

- Logs in once per account with a browser; tokens are refreshed and saved on every run.
- Several accounts (logins) side by side; each remote remembers which account it uses.
- Named remotes, like rclone: one SharePoint library or a personal OneDrive each.
- Reads slide text through HTTP Range requests, so only the slide XML is fetched, never the whole file.
- No rclone needed at runtime. Dependencies: `pyyaml`, `requests`.

## Server

`server/` is a web server built on this package. It holds the accounts and remotes, so other
machines, scripts and agents need only an API key (HTTP or MCP), and it can read straight from
a sharing link. It imports `sharepointfiles` from here and reads with read-only scopes. It can
also upload new files and replace a file's content, but only when that is switched on in
config.yaml, by an admin for everyone, and by each person for their own account, and only
into remotes an admin marks writable. Accounts come
from this CLI's `config/config.yaml`, imported on its Microsoft accounts screen or with
`scripts/run.sh manage sp-import ../config/config.yaml`. See [server/README.md](server/README.md).

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
cp config/config.example.yaml config/config.yaml
```

Fill in `auth.client_secret` in `config/config.yaml` with the output of:

```bash
rclone reveal _JUdzh3LnKNqSPcf4Wu5fgMFIQOI8glZu_akYgR8yf6egowNBg-R
```

Then log in (opens a browser):

```bash
.venv/bin/sharepointfiles login wright
```

`wright` is the account name; pick any. The token is saved in `config/config.yaml` and renewed on every run. It only expires
after about 90 days without use, or if the account's sessions are revoked; then run
`login <account>` again.

## Accounts

Each login is a named account with its own token. Log in to as many as you need; the browser
asks which Microsoft user to use:

```bash
sharepointfiles login wright        # first login becomes the default account
sharepointfiles login personal      # another user or tenant
sharepointfiles accounts            # list them (* = default)
sharepointfiles account default personal
sharepointfiles account rm personal # only when no remote uses it
```

`--account NAME` (before the command) picks the account for `login`, `import`, `remote add`,
`ls me`, `ls <host> <site-path>` and `pptx`; without it the default account is used.
Remotes remember the account they were added with, so `ls <remote>` needs no flag:

```bash
sharepointfiles --account personal remote add Photos me
sharepointfiles ls Photos .pptx
```

Logging in again to an existing account renews its token. If the browser login is a different
user than the one the account was made with, it is refused; use a new account name instead.

Configs from before accounts existed (one `auth.refresh_token`) are moved to an account named
`default` automatically on first run, with every existing remote pinned to it.

## Remotes

Add a remote in one of three ways:

```bash
sharepointfiles remote add MyOneDrive me                                  # your personal OneDrive
sharepointfiles remote add Lab contoso.sharepoint.com sites/MyLab          # a site with one library
sharepointfiles remote add Lab contoso.sharepoint.com sites/MyLab Documents   # pick a library by name
sharepointfiles remote add Archive drive b!AbC...                          # any drive by id
```

If a site has several libraries and none is named, the command lists them so you can pick one.

Or copy an existing OneDrive remote from rclone:

```bash
sharepointfiles import CoNNECT
```

`import` copies the remote's `drive_id` and `drive_type`, then looks up its name and URL.
It takes rclone's token only if that token still works, so it never replaces a working login.

Manage remotes:

```bash
sharepointfiles remotes             # list
sharepointfiles remote rm Archive   # remove
```

The name `me` is reserved for your own OneDrive.

## Commands

| Command | What it does |
|---|---|
| `login [account]` | Browser login for an account; saves its refresh token |
| `accounts` | List accounts (`*` = default) |
| `account default <name>` | Set the default account |
| `account rm <name>` | Remove an account no remote uses |
| `import <rclone-remote>` | Copy a OneDrive remote (and its token, if still valid) from rclone.conf |
| `remote add <name> me` | Remote for your personal OneDrive |
| `remote add <name> <host> <site-path> [library]` | Remote for one SharePoint library |
| `remote add <name> drive <drive_id>` | Remote for any drive by id |
| `remote rm <name>` | Delete a remote |
| `remotes` | List remotes |
| `ls <remote> [.ext]` | Walk a remote with its own account, optionally only files ending in `.ext` |
| `ls me [.ext]` | Walk your personal OneDrive |
| `ls <host> <site-path> [.ext]` | Walk every library on a site |
| `pptx <drive_id> <item_id>` | Print slide text of one `.pptx` |
| `pptx --layout <drive_id> <item_id>` | Print a `.pptx`'s layout as JSON: theme, fonts, colors, positions, tables, pictures, shape outlines as SVG paths |
| `pptx --index <drive_id> <item_id>` | Print each slide's stable id, title and change hash as JSON |
| `docx <drive_id> <item_id>` | Print a `.docx` as Markdown: headings, lists, tables, links, footnotes |
| `docx --json <drive_id> <item_id>` | Print a `.docx`'s blocks, comments, notes, headers and footers as JSON |
| `docx --outline <drive_id> <item_id>` | Print a `.docx`'s headings with block ranges and change hashes as JSON |
| `xlsx <drive_id> <item_id>` | Print a `.xlsx`'s sheets, used ranges, tables and named ranges as JSON |
| `xlsx <drive_id> <item_id> <sheet> [range]` | Print a sheet's cells (or a range such as `A1:F50`) as a Markdown table |
| `xlsx --json <drive_id> <item_id> <sheet> [range]` | Print a sheet's values, formulas, notes and merged ranges as JSON |
| `download <url \| remote:path> [-o FILE]` | Download a whole file (to its own name in the current folder by default) |
| `open <url \| remote:path>` | Open a file in desktop PowerPoint/Word/Excel (co-authoring), others in the browser |
| `open --web <url \| remote:path>` | Open a file in Office for the web (default browser) |

`ls` prints size, last-modified time, item id and path, for example:

```bash
sharepointfiles ls Lab .pptx
sharepointfiles pptx <drive_id from the == line> <item_id from a file line>
```

Run as `.venv/bin/sharepointfiles` (or `spf`), `python -m sharepointfiles`, or plain `sharepointfiles`
with the venv activated. `ls` walks every folder, so large drives take a while.

## Opening files in Office

```bash
spf open "https://contoso.sharepoint.com/sites/Lab/Shared Documents/Talks/New.pptx"
spf open "Lab:Talks/New.pptx"
spf open --web "Lab:Talks/New.pptx"     # Office for the web, in the default browser
```

`spf` is a short alias for `sharepointfiles`. The file opens from SharePoint in its desktop
app, so AutoSave and live co-authoring work as usual. On macOS this runs
`open -a "Microsoft PowerPoint" <url>`; elsewhere it uses the `ms-powerpoint:ofe|u|<url>` scheme
(not yet tested on Windows). `--web` opens the file's SharePoint edit link instead.
To run `spf` from any folder, link it onto your PATH, for example
`ln -s "$PWD/.venv/bin/spf" ~/.local/bin/spf`.

## Editing files from other scripts

`sharepointfiles.files` opens one file by its SharePoint URL (as shown in the file's Properties),
by `remote:path`, or by `(remote, path)`, downloads it, and uploads it back. Install the library for the file type you edit:
`pip install -e '.[pptx]'` (python-pptx), `'.[docx]'` (python-docx), `'.[xlsx]'` (openpyxl),
or `'.[office]'` for all three.

```python
from sharepointfiles.files import open_pptx, save_pptx

prs, ref = open_pptx("https://contoso.sharepoint.com/sites/Lab/Shared Documents/Talks/New.pptx")
# or: open_pptx("Lab:Talks/New.pptx")
prs.slides[0].shapes.title.text = "New title"
save_pptx(prs, ref)
```

Word and Excel files work the same way:

```python
from sharepointfiles.files import open_docx, save_docx, open_xlsx, save_xlsx

doc, ref = open_docx("Lab:Reports/Summary.docx")
doc.add_paragraph("Added from a script.")
save_docx(doc, ref)

wb, ref = open_xlsx("Lab:Data/Results.xlsx")
wb["Sheet1"]["A1"] = "Updated"
save_xlsx(wb, ref)
```

A URL inside a remote's library uses that remote's account; any other URL is resolved by Graph
with the default account. The config is `./config/config.yaml` if it exists, otherwise this
project's `config/config.yaml`, so scripts can run from any folder (or pass `config=`).

Saving sends the eTag read at open time: if the file changed on SharePoint in between,
`FileChangedError` is raised instead of overwriting it (`save_pptx(prs, ref, force=True)` overwrites;
the same for `save_docx` and `save_xlsx`).
`FileLockedError` means SharePoint has the file locked. This is download-edit-upload, not live
co-authoring, and python-pptx, python-docx and openpyxl only keep the parts of a file they
understand, so check a file after its first round trip. openpyxl in particular drops charts,
images and pivot tables it cannot rebuild, and a workbook saved by it has no cached formula
results until Excel recalculates it; never save one opened with `data_only=True`, which replaces
formulas with values. `open_xlsx` keeps macros in `.xlsm` files. For other file types use
`resolve`, `download` and `upload` directly. Content over 4 MB is sent in an upload session.
`sharepointfiles.upload.create` puts a new file into a folder; it never overwrites unless asked
to with `conflict="replace"`.

## Configuration

Everything lives in `config/config.yaml` (gitignored, written with mode 600).
`config/config.example.yaml` is the committed template with notes on each field.

```yaml
auth:
  client_id: b15665d9-eda6-4092-8539-0eec376afd59   # rclone's built-in OneDrive app
  client_secret: ...                                # rclone reveal output
  tenant: common
  redirect_port: 53682
  scopes: Files.Read ... offline_access
  default_account: wright                           # used when --account is not given
accounts:
  wright:
    username: someone@wright.edu                    # read from the token
    refresh_token: ...                              # written by login/import
rclone:
  config_path: ~/.config/rclone/rclone.conf         # only used by import
remotes:
  Lab:
    account: wright
    drive_type: documentLibrary
    drive_id: b!...
    name: Documents
    web_url: https://...
    source: contoso.sharepoint.com sites/MyLab
```

No environment variables are read. Use `--config PATH` before the command to point at
another file:

```bash
sharepointfiles --config ~/other.yaml remotes
```

The file is rewritten whenever a token rotates, so comments added to `config.yaml` are
not kept; keep notes in `config.example.yaml`.

## How it works

- **Auth:** OAuth authorization-code flow against rclone's built-in OneDrive app, tenant
  `common`, redirect `http://localhost:53682/`. One refresh token per account; it covers
  every remote of that account.
- **Walking:** Microsoft Graph `/sites/{host}:/{path}` → `/sites/{id}/drives` →
  recursive `/drives/{id}/items/{id}/children`, following `@odata.nextLink` and retrying
  on 429 and 5xx.
- **Reading .pptx:** gets the item's `@microsoft.graph.downloadUrl`, wraps it in a seekable
  `HttpRangeFile` (one HTTP Range request per read) behind `io.BufferedReader`, opens it with
  `zipfile`, reads the deck order from `ppt/presentation.xml` and its rels, and parses only the slide XML
  for `<a:t>` text.
- **Reading .docx:** the same range reads, fetching only the XML parts (`word/document.xml`,
  styles, numbering, comments, notes, headers); tracked changes read as accepted.
- **Reading .xlsx:** the same range reads: the workbook's small parts, its shared text, and only
  the sheet asked for, streamed and left once the range is read. Values are as Excel saved them.

## Code layout

```
sharepointfiles/
  cli.py      command dispatch
  config.py   load/save config/config.yaml (atomic write, mode 600)
  auth.py     browser login, token refresh, rclone import (per account)
  graph.py    Graph client: drives, library picking, recursive walk
  pptx.py     HttpRangeFile and slide text extraction
  docx.py     Word text in reading order, Markdown and outline
  xlsx.py     Excel sheets, cells, formulas and notes
config/
  config.example.yaml
pyproject.toml
```

## Design rules

- No OneDrive sync client and no full file downloads to disk.
- No msal, python-pptx or Office365-REST-Python-Client; keep dependencies to `pyyaml` and `requests`.
- All user settings in `config/config.yaml`; no environment variables.
- Keep the code simple.

## Known limits

- Plain `pptx` output is slide text only; speaker notes come with `pptx --layout` (and the
  server's `sp_read_pptx` with `detail=layout`).
- `/root/delta` would be faster than a recursive walk for big libraries (needs the path
  rebuilt from `parentReference.id`).

## Fallback if rclone's app is blocked

Use the browser cookies `FedAuth` and `rtFa` with SharePoint REST:
`/_api/web/GetFolderByServerRelativePath(decodedurl='...')/Files` and `/Folders`.
Direct file URLs accept Range requests with the Cookie header. There is no refresh;
the cookies expire.
