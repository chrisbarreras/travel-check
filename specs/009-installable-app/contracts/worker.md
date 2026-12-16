# Contract: the service worker

Scope: the site's base address. The first rule that matches applies.

| # | Request | Answer |
|---|---|---|
| 1 | `POST <base>share` | Keep the shared text on the device, then redirect (303) to `<base>?share=1`. Never sent on |
| 2 | Opening a page in scope (`GET`, navigation) | The network, past the browser's HTTP cache (`cache: "no-cache"`). The saved `index.html` (this build's, else another's) on a network error, a 5xx answer, or after 4 s without an answer. Without a copy: the network's answer, whatever it is. When `?share=1` is answered with a redirect, the site has moved: the kept text is deleted |
| 3 | `GET` of a file whose address names its content: `assets/…`, or `data/…?v=…` | The saved file, from any build's copy; the network if none has it |
| 4 | `GET` of another saved file (map style, manifest, icons) | The network; the saved file in the same cases as rule 2 |
| 5 | Anything else: other origins (data service, map tiles), other methods | Not touched |

## Saving

1. On install, every file of the list is fetched with its checksum and `cache: "no-cache"`, `index.html` first and alone.
2. When all have arrived, they are stored, `index.html` last. When one fails, nothing is stored and the install fails.
3. When the browser asks to save data, nothing is fetched or stored, and the worker still installs (rule 1). After each page load, the page asks the worker to save a missing copy.
4. On start, open pages are taken over. Copies of other builds are deleted once this build has its own: checked on start and after each page load, and left to the newer worker when one is being installed or waits.

## Share entry (manifest)

`POST`, `multipart/form-data`, fields `title`, `text`, `url`. No files.

## Build settings

| Setting | Empty | Set |
|---|---|---|
| `SITE_DOMAIN` (repository variable) | Base `/travel-check/` | Base `/` |
| `ANDROID_CERT_SHA256` (repository variable) | No ownership file | `/.well-known/assetlinks.json` for `codes.barreras.travelcheck`; several fingerprints are separated by commas. A malformed one fails the build. `check-pwa.mjs` requires the file when it is set, and its absence when not |
| `OFFLINE_COPY` (repository variable) | The worker above | `off`: a worker that deletes the copies (not a pending worker's) and follows rule 1 only. It takes over when the site's pages are closed, as every new version does |
