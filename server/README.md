# SharePointFiles Server

The `sharepointfiles` CLI as a web server. It holds the Microsoft accounts and remotes, so
any computer, script or agent can list SharePoint and OneDrive files and read `.pptx` slide
text with only an API key: no install and no Microsoft sign-in on each machine.

It imports the `sharepointfiles` package from this repository's root (`../sharepointfiles`)
rather than copying it, so the Graph calls, the remotes and the Range-request `.pptx`
reading live in one place, and the CLI keeps working on its own. Every read uses read-only
Microsoft scopes: `Files.Read Files.Read.All Sites.Read.All offline_access`. Writing is off
by default; see [Writing files](#writing-files).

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

## Writing files

Off by default. Every one of these must be on, and each starts off:

1. `sharepoint.write_enabled: true` in `config/config.yaml` (the owner can also set it on the
   Settings screen). It applies live, without a restart. This is the ceiling: while it is off,
   the write routes and both switches below answer 404, and the MCP tools are not listed.
2. **Writes for everyone**: the switch at the top of the Remotes screen. Any admin may flip
   it, from their own browser session (`POST /api/admin/sp/writes`).
3. **Each person's own switch**: "Allow writes from my account" on the Account screen. Only
   the person turns theirs on, and only from a browser session
   (`POST /api/account/sp-writes`), so an API key or an MCP client can never turn writing on
   for itself. It covers the browser, that person's API keys and MCP alike. An admin may
   switch anyone's off (**Stop writes** on the Users screen, or
   `POST /api/admin/users/{id}/sp-writes-off`), never on; only the owner does this to
   another admin.
4. On the Remotes screen, an admin switches **Writes** on for each remote that should take
   uploads. Only an admin's own browser session can do this: an API key cannot make a
   remote writable. Adding a remote again under the same name makes it read-only again.

A write refused by switch 2 or 3 answers 403 and says which one is off.

Then users and admins (never viewers) can, over HTTP or MCP:

- `sp_upload` (`POST /api/sp/upload`): put a new file into a folder. A name that is already
  taken is refused (409), or renamed with `conflict=rename`. This never overwrites.
- `sp_replace` (`POST /api/sp/replace`): write new content over an existing file. It needs
  `if_match`, the etag from `sp_get_item`. If the file changed since then, nothing is written
  (409). SharePoint keeps the old version in the file's version history.

The bytes never go in that call. They are one of the caller's own files on this server, sent
first with `files_start_upload`, its pieces, then `files_finish_upload` (`/api/files`), with
the same limits as any upload (`files.max_file_bytes`). Files over 4 MB go to Graph in an
upload session, 10 MB at a time. A write always goes through the writable remote's own
account, and each one is in the activity log.

A token with the write scopes (`sharepoint.write_scopes`) is fetched only when writing.
Accounts imported from the CLI already have write consent. An account first signed in on
this server while writing was off has read-only consent. Its first write is refused with a
409 that says so. Sign it in again on the Microsoft accounts screen (with writing on, the
sign-in asks for write access).

Nothing here edits inside a file, moves, renames or deletes.

## Docker

`docker/run.sh` builds with the package passed in as a named build context
(`--build-context sharepointfiles=../sharepointfiles`, in `docker/lib.sh`). The Dockerfile
copies it to `/app/sharepointfiles`. For the Cloudflare tunnel settings, see
`~/.claude/skills/python-webserver/references/deploy-cloudflare.md`.
