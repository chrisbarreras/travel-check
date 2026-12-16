# Review: Installable App

Each round is a new `feature-reviewer` agent with no prior context.

## Round 1 (2026-12-16): CHANGES REQUIRED

| Finding | Severity | Answer |
|---|---|---|
| After a data update, the notice said that the examples work offline, but they did not load: the old worker did not know the new page's addresses, and any copy counted as "saved" | BLOCKING | Fixed. Files whose address names their content come from any build's copy. The notice checks that a complete copy holds this page's own data. Failed requests are no longer kept. New browser test with two data versions; the test server now forbids caching, which had hidden the fault |
| The domain guide's checked run comes before the certificate | SHOULD-FIX | Fixed: step 6 says that the check is expected to fail, and step 8 runs it again |
| The documents understate when shared text leaves the device | SHOULD-FIX | Fixed in two ways. With `OFFLINE_COPY=off`, a small worker stays and keeps shares on the device. The two remaining cases (a store app never opened, storage cleared) are named in the methodology, the ADR, the research, the spec and the guide's data safety paragraph |
| The manifest's `id` named the host's root | SHOULD-FIX | Fixed: no `id`. A build check and a browser test of the computed identity |
| Data saver could remove a copy, or prevent one for a whole build | SHOULD-FIX | Fixed: an earlier copy is deleted only when the new one exists, and stays in use; the page asks the worker to save a missing copy after each load |
| Broken link in architecture.md | NIT | Fixed |

While testing these fixes, taking over at once (`skipWaiting`) in the switch-off worker left about 1 in 20 page openings unanswered in Chromium. It now takes over when the site's pages are closed, as every new version does.

## Round 2 (2026-12-16): CHANGES REQUIRED

| Finding | Severity | Answer |
|---|---|---|
| Just after a deploy, the browser's HTTP cache could answer with the previous page, whose scripts were gone: a blank page, online and offline | BLOCKING | Fixed: page openings go past the HTTP cache. The test server can now send the live site's `max-age=600`. Two new browser tests, online and offline, fail without the fix |
| Offline without a copy, a lookup said that example flights are not on the example routes | BLOCKING | Fixed: the lookup knows whether every example route loaded. If not, it says that the flights could not be checked, or that there may be more matches, with Retry. Component and browser tests |
| "Waking the data service" stayed for up to 5 seconds after the connection dropped | SHOULD-FIX | Fixed: the pause and a request without an answer both end when the connection drops. Unit tests |
| The ownership file in the build was not tested | SHOULD-FIX | Fixed: `check-pwa.mjs` requires it when the setting is set and its absence when not. CI builds both ways |
| After the domain move, text shared to an app installed at the old address stayed on the device | SHOULD-FIX | Fixed: the worker deletes the text when the site answers with a redirect. Browser test. The guide and the methodology say what happens and what to do |
| Old copies remained after a copy was saved late | NIT | Fixed: cleaned up after each page load, except while a newer worker is pending. Unit tests |

## Round 3 (2026-12-16): APPROVE

| Finding | Severity | Answer |
|---|---|---|
| The map stayed blank when the site hung or failed, although its style was saved | SHOULD-FIX | Fixed: the style falls back as the page does (5xx, or 4 s of silence). Unit test, and browser tests with every file of the site failing or silent that assert the drawn paths |
| No test that the copy is made after the page has loaded | SHOULD-FIX | Fixed: `register.test.ts` |
| Switching the offline copy back on deleted the new copy until the site was closed | NIT | Fixed: nothing is deleted while another worker is pending. Browser test |
| "These itineraries need a connection." was not in the contract or tested | NIT | Fixed: contract row and component test |

The new switch-off test failed at first because of the tests themselves: Playwright's `waitForFunction` returns at once for an async check, so five waits in `pwa.spec.ts` and one in `site-server.ts` did not wait. They now poll. After that, 95 of 95 runs (19 tests, 5 times each) passed.
