# spwalk

Read SharePoint / OneDrive files (mainly .pptx) from Python, rclone-style.

## Constraints (do not change without asking)
- Pure Python stdlib only. No msal, requests, python-pptx, Office365-REST-Python-Client.
- No OneDrive sync client. No full file download to disk.
- Auth reuses rclone's built-in OneDrive OAuth app:
  - client_id `b15665d9-eda6-4092-8539-0eec376afd59`
  - secret = output of `rclone reveal _JUdzh3LnKNqSPcf4Wu5fgMFIQOI8glZu_akYgR8yf6egowNBg-R`
    (obscured with AES; stdlib has no AES, so it is revealed once by hand)
  - auth code flow, redirect `http://localhost:53682/`, tenant `common`
  - refresh token stored in `~/.config/spwalk.json` (0600)
  - `import <remote>` copies the refresh token from an existing rclone.conf remote
- Keep code simple. No over-engineering.

## How it works
- Walk: Graph `/sites/{host}:/{path}` -> `/sites/{id}/drives` -> recursive `/drives/{id}/items/{id}/children`, follows `@odata.nextLink`, retries 429/5xx.
- Read .pptx without full download: get `@microsoft.graph.downloadUrl`, wrap in `HttpRangeFile`
  (seekable, HTTP Range per read) + `io.BufferedReader`, open with `zipfile`, parse only
  `ppt/slides/slideN.xml`, extract `<a:t>` text.

## Known limits / open items
- Slide order is by file number; true order is in `ppt/presentation.xml` + rels.
- Speaker notes (`ppt/notesSlides/`) not read yet.
- `/root/delta` would be faster for big libraries (needs path rebuild from parentReference.id).

## Backup auth (if rclone app is blocked)
- Browser cookies `FedAuth` + `rtFa` with SharePoint REST:
  `/_api/web/GetFolderByServerRelativePath(decodedurl='...')/Files` and `/Folders`,
  direct file URL supports Range with the Cookie header. No refresh; cookies expire.