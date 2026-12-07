# SharePointFiles Server

The `sharepointfiles` CLI as a web server. It holds the Microsoft accounts and remotes, so
any computer, script or agent can list SharePoint and OneDrive files and read `.pptx` slide
text with only an API key: no install and no Microsoft sign-in on each machine.

It imports the `sharepointfiles` package from this repository's root (`../sharepointfiles`)
rather than copying it, so the Graph calls, the remotes and the Range-request `.pptx`
reading live in one place, and the CLI keeps working on its own. Microsoft scopes here are
read-only: `Files.Read Files.Read.All Sites.Read.All offline_access`.

Built from the `python-webserver` skill (`.skill-origin.yaml`): link-based sign-in, API
keys, MCP at `/mcp`, encrypted SQLite, Docker.

## Run it

```bash
cd server
scripts/run.sh            # (re)starts it, prints the URL
scripts/login.sh          # a login link for the owner
```

For plain `http://` on this machine only, set `server.secure_cookies: false`. Set it back to
`true` behind the tunnel.

## Microsoft accounts

The CLI signs in through rclone's app, which only sends a sign-in back to
`http://localhost:53682/`. Either of these puts an account on the server:

- **Import the CLI's config.yaml.** On the Microsoft accounts screen, paste or choose
  `../config/config.yaml`. From a shell on the server machine, run
  `scripts/run.sh manage sp-import ../config/config.yaml`. Each account's sign-in is tried
  first, and only the ones that work are saved, with their remotes and the app's client
  secret. The CLI and the server then refresh their own copies independently.
- **Sign in here.** On the same screen, name the account and open Microsoft's sign-in.
  Afterwards the browser lands on a `http://localhost:53682/?code=...` page that does not
  load. Paste that address back.

A daily `sp-keepalive` job refreshes every account so none expires from disuse. A failure
shows on the Jobs screen and fires the `ms_account.failed` webhook.

## Reading files

Anyone signed in may read, browser or API key, viewers included. A `target` is `me`, a remote, `remote:path`, or any
`https://` SharePoint or OneDrive address: a file or folder's own address, a `Doc.aspx`
link, or a sharing link.

```bash
KEY=...   # make one on the API keys screen
curl -H "Authorization: Bearer $KEY" "https://<host>/api/sp/items?target=CoNNECT&recursive=true&ext=.pptx"
curl -H "Authorization: Bearer $KEY" -G "https://<host>/api/sp/pptx" --data-urlencode "target=<sharing link>"
```

Agents: `claude mcp add --scope user --transport http sharepoint https://<host>/mcp --header "Authorization: Bearer $KEY"`
gives the `sp_list_items`, `sp_read_pptx`, `sp_read_docx`, `sp_read_xlsx`, `sp_get_item`, `sp_download_url`, `sp_media`,
`sp_render`, `sp_list_remotes`, `sp_list_accounts` and `sp_list_libraries` tools (and the admin
ones to an admin key). `sp_read_pptx` with `detail=layout` gives everything needed to redraw a deck
(theme, fonts, colors, positions, tables, backgrounds, and each shape's exact outline as an SVG path
with its adjust values), `sp_read_docx` a Word document's text in reading order (headings, lists,
tables, comments, footnotes, headers; or as Markdown; or an outline with a hash per section),
`sp_read_xlsx` an Excel sheet's values, formulas, notes and merged ranges (or a Markdown table, or
just the sheets, tables and named ranges),
`sp_media` the pictures and embedded fonts either names (`fonts=ttf` unpacks PowerPoint's compressed
EOT fonts and Word's obfuscated ones to plain TrueType), `sp_render` Microsoft's own rendering of a
deck, Word document or Excel workbook as PNGs or a PDF, and `sp_download_url` a short-lived
pre-authenticated address for the whole file. Keep a reply's `ctag` and pass it back as `if_none_match` to learn in one call whether a file changed.

To follow a deck that changes, ask `sp_read_pptx` with `detail=index` first: a small reply with each
slide's stable `id`, title and `hash`. Compare the hashes with the last ones kept and fetch only the
changed slides with `slides=id:258,id:261`; a changed `theme_hash` means every slide's look changed.
Pictures carry a `hash` too, so one already fetched need not be fetched again.
Every route is in `config/api.md`, and every tool is in `config/mcp.md`.

Limits worth knowing:
- A recursive walk of a big library takes as long as Graph takes (30-50 s for a large
  one), and stops at `sharepoint.walk_max_items`. Its pages are cached for
  `sharepoint.walk_cache_seconds`.
- Cloudflare cuts a request off at 100 s.
- Every address gets `server.rate_limit_max` calls a minute (120). Raise it if an agent
  makes many calls.

## Docker

`docker/run.sh` builds with the package passed in as a named build context
(`--build-context sharepointfiles=../sharepointfiles`, in `docker/lib.sh`). The Dockerfile
copies it to `/app/sharepointfiles`. For the Cloudflare tunnel settings, see
`~/.claude/skills/python-webserver/references/deploy-cloudflare.md`.
