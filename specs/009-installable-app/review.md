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
