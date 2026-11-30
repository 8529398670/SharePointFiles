# SharePointFiles

Walk SharePoint and OneDrive libraries from Python and read the text of `.pptx` files
without downloading them, rclone-style.

- Logs in once with a browser; the token is refreshed and saved on every run.
- Named remotes, like rclone: one SharePoint library or a personal OneDrive each.
- Reads slide text through HTTP Range requests, so only the slide XML is fetched, never the whole file.
- No rclone needed at runtime. Dependencies: `pyyaml`, `requests`.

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
.venv/bin/sharepointfiles login
```

The token is saved in `config/config.yaml` and renewed on every run. It only expires
after about 90 days without use, or if the account's sessions are revoked; then run
`login` again.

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
| `login` | Browser login; saves the refresh token |
| `import <rclone-remote>` | Copy a OneDrive remote (and its token, if still valid) from rclone.conf |
| `remote add <name> me` | Remote for your personal OneDrive |
| `remote add <name> <host> <site-path> [library]` | Remote for one SharePoint library |
| `remote add <name> drive <drive_id>` | Remote for any drive by id |
| `remote rm <name>` | Delete a remote |
| `remotes` | List remotes |
| `ls <remote> [.ext]` | Walk a remote, optionally only files ending in `.ext` |
| `ls me [.ext]` | Walk your personal OneDrive |
| `ls <host> <site-path> [.ext]` | Walk every library on a site |
| `pptx <drive_id> <item_id>` | Print slide text of one `.pptx` |

`ls` prints size, last-modified time, item id and path, for example:

```bash
sharepointfiles ls Lab .pptx
sharepointfiles pptx <drive_id from the == line> <item_id from a file line>
```

Run as `.venv/bin/sharepointfiles`, `python -m sharepointfiles`, or plain `sharepointfiles`
with the venv activated. `ls` walks every folder, so large drives take a while.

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
  refresh_token: ...                                # written by login/import
rclone:
  config_path: ~/.config/rclone/rclone.conf         # only used by import
remotes:
  Lab:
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

The file is rewritten whenever the token rotates, so comments added to `config.yaml` are
not kept; keep notes in `config.example.yaml`.

## How it works

- **Auth:** OAuth authorization-code flow against rclone's built-in OneDrive app, tenant
  `common`, redirect `http://localhost:53682/`. One refresh token covers every remote.
- **Walking:** Microsoft Graph `/sites/{host}:/{path}` → `/sites/{id}/drives` →
  recursive `/drives/{id}/items/{id}/children`, following `@odata.nextLink` and retrying
  on 429 and 5xx.
- **Reading .pptx:** gets the item's `@microsoft.graph.downloadUrl`, wraps it in a seekable
  `HttpRangeFile` (one HTTP Range request per read) behind `io.BufferedReader`, opens it with
  `zipfile`, and parses only `ppt/slides/slideN.xml` for `<a:t>` text.

## Code layout

```
sharepointfiles/
  cli.py      command dispatch
  config.py   load/save config/config.yaml (atomic write, mode 600)
  auth.py     browser login, token refresh, rclone import
  graph.py    Graph client: drives, library picking, recursive walk
  pptx.py     HttpRangeFile and slide text extraction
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

- Slides come out in file-number order; the true order is in `ppt/presentation.xml` and its rels.
- Speaker notes (`ppt/notesSlides/`) are not read yet.
- `/root/delta` would be faster than a recursive walk for big libraries (needs the path
  rebuilt from `parentReference.id`).
- One login covers all remotes; a remote on a different account would need its own token.

## Fallback if rclone's app is blocked

Use the browser cookies `FedAuth` and `rtFa` with SharePoint REST:
`/_api/web/GetFolderByServerRelativePath(decodedurl='...')/Files` and `/Folders`.
Direct file URLs accept Range requests with the Cookie header. There is no refresh;
the cookies expire.
