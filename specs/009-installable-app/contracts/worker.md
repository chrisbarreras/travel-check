# Contract: the service worker

Scope: the site's base address. The first rule that matches applies.

| # | Request | Answer |
|---|---|---|
| 1 | `POST <base>share` | Keep the shared text on the device, then redirect (303) to `<base>?share=1`. Never sent on |
| 2 | Opening a page in scope (`GET`, navigation) | The network. The saved `index.html` on a network error, a 5xx answer, or after 4 s without an answer. Without a copy: the network's answer, whatever it is |
| 3 | `GET` of a saved file whose address names its content | The saved file; the network if it is missing |
| 4 | `GET` of another saved file (map style, manifest, icons) | The network; the saved file on a network error |
| 5 | Anything else: other origins (data service, map tiles, fonts of other alphabets), other methods | Not touched |

## Saving

1. On install, every file of the list is fetched with its checksum and `cache: "no-cache"`.
2. When all have arrived, they are stored. When one fails, nothing is stored and the install fails.
3. When the browser asks to save data, nothing is fetched or stored, and the worker still installs (rule 1).
4. On start, copies of other builds are deleted and open pages are taken over.

## Share entry (manifest)

`POST`, `multipart/form-data`, fields `title`, `text`, `url`. No files.

## Build settings

| Setting | Empty | Set |
|---|---|---|
| `SITE_DOMAIN` (repository variable) | Base `/travel-check/` | Base `/` |
| `ANDROID_CERT_SHA256` (repository variable) | No ownership file | `/.well-known/assetlinks.json` for `codes.barreras.travelcheck`; several fingerprints are separated by commas. A malformed one fails the build |
| `OFFLINE_COPY` (repository variable) | The worker above | `off`: a worker that deletes the copies and unregisters; no registration; no share entry |
