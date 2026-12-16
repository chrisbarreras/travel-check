# ADR-0019: A small service worker of our own; the site first, the saved copy as fallback

- **Status:** Accepted (2026-12-16, with feature 009, `installable-app`)
- **Date:** 2026-12-16

## Context

The site must install to a phone, open without a connection with the example routes, and take text shared from other apps. Only a service worker can do the last two. Three properties of this site limit how it may work:
- **The page and its data belong together.** The page refuses data-service answers of another data version (specs/006 FR-012). An old saved page shown online would lose search after each data update.
- **Figures must be the published ones.** A page must never meet data files of another build.
- **Pasted text stays in the browser** (decision D11), and a shared booking holds the same personal data.

## Decision

A hand-written worker with five rules ([contract](../../specs/009-installable-app/contracts/worker.md)), bundled by our own build step, without a library:
- **The site first.** Pages come from the network. The saved page is used only when the site is unreachable, fails, or stays silent for 4 seconds.
- **One build, one copy.** The worker holds a list of the build's files with their checksums. It saves all of them or none. Data files are requested with the build's data version in the address, so a page and saved data of different builds never match. A file whose address names its content may come from any build's copy, because the same address is the same file.
- **Shared text is a form post that the worker answers on the device.** It is deleted when the page has read it.
- **The data service and the map's tiles are never touched.**
- **A way out:** the setting `OFFLINE_COPY=off` builds a worker that deletes the copies and only receives shared text. It does not remove itself, because an installed app keeps its share entry and the next share would go to the host.

## Alternatives

- **Workbox through `vite-plugin-pwa`:** less code of our own, but its usual pattern shows the saved copy first, it adds a dependency tied to Vite's versions, and the share rule would still be ours.
- **A `GET` share target:** no worker rule needed, but the whole text would be sent to the host in the address.

## Consequences

- Online, the site behaves as before. A visitor never needs a second visit to see a new version.
- The offline copy is of the visitor's last installed build. It can be older than the live site, and the footer shows its build date.
- The worker is about 230 lines that we maintain. Its rules have unit tests, and the built site is tested offline in a real browser, before and after each deploy.
- Without a worker on the device, a share goes to the host, which refuses it. That happens when a store app is never opened before its first share, and when the browser's storage was cleared while the app stayed installed. The page cannot prevent either.
