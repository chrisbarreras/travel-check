# Implementation Plan: Installable App

**Branch**: `009-installable-app` | **Date**: 2026-12-16 | **Spec**: [spec.md](spec.md)

**Approval**: the owner's instruction of 2026-12-15 (run Phase 2 unattended, adopt the recommended decisions, merge when checks pass) stands in for the plan approval.

## Summary

The build gains three things:
- a web app manifest with icons and a share entry;
- a service worker of our own, which saves one build's files, serves them only when the site cannot be reached, and receives shared text on the device;
- two optional settings, for the custom domain and the Google Play ownership file.

The page gains an offline notice, immediate "needs a connection" answers, the shared text in the paste box, and an install button in the footer. The data service only gains one allowed origin.

## Technical Context

- **Languages:** TypeScript with React 19 (web); one line of Python (API settings).
- **Dependencies:** no new ones (decision D30).
- **Storage:** the browser's Cache Storage: one copy per build, and one entry for shared text until it is read.
- **Testing:**
  - Vitest: the worker's rules with stand-in caches and fetch, the share text, the offline answers, the notice and the install button;
  - a build check: the manifest, its icons' real sizes, and the saved list against the built files;
  - Playwright: offline, share, notice, axe, keyboard and one visual, with the service worker allowed only in its own spec;
  - the live smoke check: the deployed site installs its worker and reopens offline.
- **Performance:** an offline copy of at most 800 KB compressed, made after the page has loaded; the existing budgets do not change.

## Constitution Check

| Principle | Status | How |
|---|---|---|
| I. Statistical honesty | Pass | Offline figures are the build's own files, checked by checksum, with the same definitions, samples and dates. The notice claims a saved copy only when there is one |
| II. Automated verification | Pass | Every rule of the worker has unit tests, and the built site is tested offline in a real browser. No manual step is needed to be done |
| III. Thin slices | Pass | The out-of-scope list is in the spec. The owner's steps are a guide, not part of done |
| IV. One contract | Pass | No data shape changes |
| V. Accessible and clear | Pass | The notice is a live region with text. The install control is a labelled button. Axe, keyboard and 320 px checks |
| VI. Simplicity | Pass | No dependency or service. The service worker is new complexity; see Complexity Tracking |

## Project Structure

```text
web/
  public/manifest.webmanifest      the app description
  public/icons/                    icon.svg, PNGs made by scripts/icons.mjs
  build/pwa.ts                     build plugins: saved list, worker build, ownership file
  src/sw/worker.ts                 the worker's rules, as plain functions over caches and fetch
  src/sw/index.ts                  connects the rules to the browser's events
  src/sw/remove.ts                 the replacement that removes the offline part (FR-019)
  src/app/register.ts              registers the worker after load
  src/app/online.ts                online state, and whether a copy is saved
  src/app/share.ts                 takes the shared text once
  src/app/install.ts               the browser's install offer
  src/components/OfflineNotice.tsx, InstallButton.tsx
  src/data/                        data version in the address; "offline" answers
  src/search/, src/explorer/       messages for "offline"; the shared text in the paste box
  scripts/check-pwa.mjs            build check
  tests/                           unit, component, e2e/pwa.spec.ts, a11y, keyboard, visual, smoke
api/src/travelcheck_api/settings.py   + https://travelcheck.barreras.codes
.github/workflows/web.yml          SITE_DOMAIN, ANDROID_CERT_SHA256, include-hidden-files
docs/app-release.md                the owner's guide
docs/adr/0019-own-service-worker.md
```

## Phases

| Phase | Work |
|---|---|
| Foundations | data version in the address, build plugins, worker rules |
| US1 | saved copy, offline answers, notice |
| US2 | share entry, worker's share rule, paste box |
| US3 | icons, manifest, install button |
| US4 | settings, ownership file, API origin, guide |
| Polish | budgets, docs, ADR, review, PR, live check |

## Complexity Tracking

| Added complexity | Why needed | Simpler alternative rejected because |
|---|---|---|
| A service worker | The only way for a site to open offline, and to receive shared text without sending it to a server | The HTTP cache does not survive offline navigation. A `GET` share target would send the text to the host (D34) |
