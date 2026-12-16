# Tasks: Installable App

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: required (constitution II), in the same change as the code.

## Phase 1: Setup

- [ ] T001 `docs/adr/0019-own-service-worker.md` (D30 to D34), and its line in `docs/adr/README.md`

## Phase 2: Foundational

- [ ] T002 Data version in the address: `staticSource` takes a version and requests `?v=…`; `web/vite.config.ts` computes it from the showcase files; tests in `web/tests/unit/data-source.test.ts`; browser tests' interceptions accept the query
- [ ] T003 The worker's rules in `web/src/sw/worker.ts` with `web/tests/unit/worker.test.ts`: saving, lifecycle and rules 1 to 5 of contracts/worker.md, for data-model.md `SavedFile.url`, `SavedFile.integrity`, `SavedFile.immutable` and `SharedText.text`
- [ ] T004 `web/build/pwa.ts`: the saved list, the bundled `sw.js`, `OFFLINE_COPY=off`; `web/src/sw/index.ts` and `remove.ts`; `web/scripts/check-pwa.mjs` in `npm run build`, and the 800 KB budget in `npm run size`

## Phase 3: US1, offline (P1)

- [ ] T005 [US1] `offline` answers: `web/src/data/api.ts`, `types.ts`, `route.ts`, `web/src/search/useSearch.ts`, with unit tests
- [ ] T006 [US1] Messages of contracts/ui.md in `LookupPanel.tsx`, `BrowsePanel.tsx`, `RouteStatus.tsx`; `OfflineNotice.tsx` and `web/src/app/online.ts`; component tests
- [ ] T007 [US1] `web/src/app/register.ts`; `web/tests/e2e/pwa.spec.ts`: all 12 routes offline with the online figures, the map's paths, a lookup, a route outside the examples, the notice, a new version online, no claim without a copy

## Phase 4: US2, share (P2)

- [ ] T008 [US2] `web/src/app/share.ts`, the shared text through `App.tsx`, `Explorer.tsx`, `FindTrip.tsx` and `LookupPanel.tsx`; component tests
- [ ] T009 [US2] Share tests in `pwa.spec.ts`: the box, the lookup, the address, no request with the text, deletion, offline; every text of `trip-texts.ts` read the same shared as pasted (unit)

## Phase 5: US3, install (P3)

- [ ] T010 [US3] `web/public/icons/` from `web/scripts/icons.mjs`, `web/public/manifest.webmanifest` and the head of `web/index.html`; checked by `check-pwa.mjs`
- [ ] T011 [US3] `web/src/app/install.ts`, `InstallButton.tsx` in the footer; component, axe and keyboard tests

## Phase 6: US4, domain and Google Play (P4)

- [ ] T012 [US4] The ownership file in `web/build/pwa.ts` with unit tests; `SITE_DOMAIN`, `ANDROID_CERT_SHA256` and `OFFLINE_COPY` in `.github/workflows/web.yml`, with hidden files included
- [ ] T013 [US4] `https://travelcheck.barreras.codes` in `api/src/travelcheck_api/settings.py`, with `api/tests/test_cors.py`
- [ ] T014 [US4] `docs/app-release.md`: the owner's steps, checks and undo

## Phase 7: Polish

- [ ] T015 Axe and keyboard at 320 and 1280 px for the notice and the button; one visual reference of the notice
- [ ] T016 README, roadmap, architecture, methodology (privacy of shared text), design.md
- [ ] T017 Full suites, both base addresses, Lighthouse; `validation.md`
- [ ] T018 Independent review rounds until APPROVE (`review.md`)
- [ ] T019 PR, merge when the checks pass, live check including offline; record it

## Dependencies

T002 to T004 come before all stories. US2 and US3 need US1's worker registration. US4 is independent after T004.
