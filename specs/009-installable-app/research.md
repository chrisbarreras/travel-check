# Research: Installable App

## R1. Our own service worker (D30)

- **Decision:** a hand-written worker. Its rules are plain functions over `caches` and `fetch`; a build plugin bundles it as one classic script with the saved list compiled in.
- **Why:** five rules cover the spec. Tests can call them directly.
- **Alternatives:** `vite-plugin-pwa` with Workbox: more code in the browser, a dependency tied to Vite's major versions, and its default pattern (saved copy first) is the one rejected in R2.

## R2. The site first, the saved copy as fallback (D31)

- **Decision:** navigations go to the network. A network error, a 5xx answer or 4 seconds of silence gives the saved page. If there is no saved page, the network's answer is awaited.
- **Why:** the page refuses data-service answers of another data version (specs/006 FR-012), so an old saved page shown online would lose search after each data update.
- **4 seconds:** longer than a slow mobile answer for a 1 KB page, and short enough not to look broken. It is a constant in `worker.ts`.

## R3. One build, one copy (D32)

- **The saved list:** every file of the offline copy with its SHA-256, computed from the built files after all other build steps.
- **Verified saving:** each file is fetched with `integrity`, so the browser itself rejects a file of another build (for example during a deploy, or from an HTTP cache). All files are fetched before any is stored; one failure stores nothing, and the browser tries again on a later visit.
- **Addresses that name their content:** script, style and font files already carry a hash. Data files get `?v=<data version>`, a hash of the showcase files, on every request. So a saved answer can only match a page of the same data.
- **Lifecycle:** the default one. A new worker waits until every page of the old one is closed, so an open page keeps its files. The old copy is deleted when the new worker starts and has its own. Until then, the old worker answers the new page's files from the new copy (review round 1). `clients.claim()` lets the first visit's page use the copy at once.

## R4. Shared text stays on the device (D34)

- **Decision:** the share entry is `POST share`, `multipart/form-data`, with the fields `title`, `text` and `url`. The worker answers it: it stores the text in its own cache entry and redirects (303) to `./?share=1`. The page reads the entry, deletes it, and clears the address.
- **Which fields:** the title and the text, on separate lines. The link only when both are empty, because the letters and digits of a link can look like a flight number.
- **When the worker is missing:** the phone sends the post to the host. GitHub Pages refuses it (405) and has no application log of bodies, but the text has left the device. It can happen when a store app is never opened before its first share, and after the browser's storage was cleared with the app still installed. Both are documented.
- **Data saver:** the worker is still registered, so that shares stay on the device; only the copy is skipped. It is saved on a later visit, once data saver is off.

## R5. Offline answers

- **Decision:** `navigator.onLine === false` is trusted, because browsers report it only when there is no network at all. The opposite is not trusted: `true` behaves as today.
- Before each attempt, and after a failed one, the API client checks it and answers `offline` at once.

## R6. Installing

- **Requirements of Chromium browsers:** HTTPS, a manifest with `name` or `short_name`, 192 and 512 px icons, `start_url` and `display`.
- **The button:** `beforeinstallprompt` is kept (without stopping the browser's own control), and `appinstalled` clears it. Safari and Firefox do not send the event, so they show no button.
- **Identity:** no `id`, so the start address identifies the app. Browsers read an `id` against the host: `./` would have named all of `chrisbarreras.github.io` (review round 1).
- **iPhone:** `apple-touch-icon` (180 px). Safari takes the name and display from the manifest.
- **Icons:** one SVG drawing (two legs meeting at a hub), rendered to PNG by a script with the already installed Playwright browser, and committed.

## R7. Domain and Google Play (D36)

- **Domain:** the build already takes its base address from `GITHUB_PAGES`. The workflow sets it from the repository variable `SITE_DOMAIN`: empty keeps `/travel-check/`; set means `/`.
- **Ownership file:** `/.well-known/assetlinks.json` with the package `codes.barreras.travelcheck` and the fingerprints in `ANDROID_CERT_SHA256`. `actions/upload-pages-artifact@v5` leaves out names that start with a dot unless `include-hidden-files: true` (read in its `action.yml`, 2026-12-16).
- **Data service:** the origin is added to the defaults now. The owner owns `barreras.codes`, so nobody else can use it.
- **Order:** the DNS record first, then the Pages setting, then the variable and a rebuild. Between the last two the site is broken for a few minutes.

## R8. Removing the offline part (FR-019)

- A broken worker would stay in visitors' browsers. The setting `OFFLINE_COPY=off` builds a `sw.js` that deletes the copies and answers nothing but the share entry (review round 1: without any worker, shares from an installed app would go to the host). Browsers fetch `sw.js` again on each visit.
