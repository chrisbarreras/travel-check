# Validation: Installable App

Run on 2026-12-16, after the fixes of review round 3. Lighthouse and the API tests ran before the reviews; the API has not changed since.

| Check | Result |
|---|---|
| Unit and component tests (web) | 1,435 passed |
| Browser tests in the pinned container (e2e, visual, axe, keyboard) | 193 passed |
| The e2e tests on the build for `/travel-check/` | 128 passed |
| API tests, with the new origin | 205 passed; pyright clean |
| Lighthouse (median of 3) | Performance 1.00 for the landing page and 0.99 for an itinerary; accessibility 1.00 |
| First view | Scripts 120 KB and data 22.5 KB compressed, unchanged budgets (150 KB each) |

## Success criteria

| Criterion | Evidence |
|---|---|
| SC-001: 12 routes offline, under 1 s each | `pwa.spec.ts`: each route's list within 1 s of choosing it, with every itinerary's path on the map; the landing figures equal the hand-checked ones |
| SC-002: size and budgets | Offline copy 666.8 KB compressed (budget 800 KB), checked in `npm run size` |
| SC-003: immediate offline answers | `api-source.test.ts`: no request and no waiting. `pwa.spec.ts`: a route outside the examples and a lookup answer at once |
| SC-004: shared equals pasted | `worker.test.ts`: every text of `trip-texts.ts`. `pwa.spec.ts`: the site's server received no post and no part of the text |
| SC-005: installable | Chromium reports no manifest error and no installability error at `/` and at `/travel-check/` |
| SC-006: accessibility | Axe finds nothing at 320 and 1280 px with the notice and the button; the button works by keyboard |

## Seen by eye

Both new reference images (the notice and the footer button at 360 px) and the maskable icon were opened and read. The existing references did not change.

## A test that failed now and then

Under load, about 1 in 7 offline openings right after the first visit failed in the tests. A log inside the worker showed that Chromium had not passed the opening to it. With a 1-second wait, 160 of 160 succeeded. The tests now wait until the browser reports that a page came through the worker; 240 of 240 runs under the same load then passed. A visitor would have to lose the connection within about a second of their first visit to meet this.

While fixing review round 1, the switch-off worker first took over at once (`skipWaiting`). About 1 in 20 page openings during that change then stayed unanswered in Chromium, so it now takes over when the site's pages are closed, as every new version does. 40 of 40 runs passed.

## Not checked

- A real share from an Android phone, and an installation on an iPhone: they need devices. The share test posts the same form that Android's Chrome sends.
- The owner's steps in `docs/app-release.md`: they need the owner's accounts. The build for a domain's root and the ownership file are tested.

## Live check

PR #24 was merged on 2026-12-16 (4caa972). The API deployed and its health answer names that commit. The site's first deploy attempt failed: GitHub's deploy step reported no uploaded site a second after the upload, although it was there. The rerun of the same job passed, with the smoke check of the live page, also offline. The previous version stayed online in between.
