# Data Model: Installable App

No API or pipeline model changes. Everything here lives in the build or in the browser.

## SavedFile (build → worker)

| Field | Rule |
|---|---|
| `SavedFile.url` | Relative to the site's base. Scripts, styles and fonts by their hashed name; data files with `?v=<data version>` |
| `SavedFile.integrity` | `sha256-<base64>` of the built file |
| `SavedFile.immutable` | True when the address names the content (a hash or `?v=`) |

The list holds: `index.html`, every script and style, the Latin fonts, every showcase file, `basemap-style.json`, the manifest and its icons. Not: `check/index.html` (the same bytes as `index.html`), other alphabets' fonts, `sw.js`.

## Copy (Cache Storage)

- **Name:** `travel-check-copy-<first 12 hex of the list's SHA-256>`. At most one per worker.
- **States:** absent → complete. There is no partial state: files are stored only after all were fetched and verified.
- **Complete:** when it holds `index.html`, which is stored last.
- **Deleted:** when a newer worker that has its own copy starts, or by the worker of `OFFLINE_COPY=off`.

## SharedText (Cache Storage, `travel-check-share`)

| Field | Rule |
|---|---|
| `SharedText.text` | Title and text on separate lines, or the link when both are empty; line ends as `\n`; trimmed; at most 20,000 characters |

Written by the worker; read once and deleted by the next page load, whatever its address.

## Page states

| State | Values |
|---|---|
| Connection | online, offline (from the browser) |
| Saved | true only when the page has a worker and a complete copy holds this page's own data version |
| Load error | + `offline` beside `unavailable` (specs/006) |
| Search fallback reason | + `offline` beside `no_service` and `unavailable` (specs/007) |
| Install offer | none, offered |
