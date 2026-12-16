# Quickstart: Installable App

Prerequisites: Node 24, `npm ci` in `web/`, Docker for the visual references.

| Check | Command (in `web/`) | Expected |
|---|---|---|
| Unit and component | `npm test` | All pass |
| Build and its checks | `npm run build && npm run size` | `check-pwa` lists the saved files; the offline copy is at most 800 KB |
| Offline, share, install | `npx playwright test --project=e2e pwa` | All pass |
| At the present address | `GITHUB_PAGES=1 npm run build`, then `PREVIEW_BASE=/travel-check/ npx playwright test --project=e2e` | All pass |
| Accessibility and keyboard | `npx playwright test --project=a11y --project=keyboard` | All pass |
| Ownership file | `ANDROID_CERT_SHA256=<fingerprint> npm run build` | `dist/.well-known/assetlinks.json` exists |
| Live, after the deploy | `npm run smoke -- <site>` | The site reopens offline |

The rules are in [contracts/worker.md](contracts/worker.md) and the texts in [contracts/ui.md](contracts/ui.md). The owner's steps are in [docs/app-release.md](../../docs/app-release.md).
