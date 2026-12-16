# Moving to the domain and publishing on Google Play

Steps that need the owner's accounts. The code is ready for them (feature `installable-app`, [spec](../specs/009-installable-app/spec.md)): each part is switched on by a repository setting, with no code change.

Do part 1 before telling people to install the app. An app installed from the old address does not move with the site: remove it and install the app again from the new address. Text shared to the old app is not looked up; it is deleted from the device.

## 1. The domain: travelcheck.barreras.codes

| # | Where | What |
|---|---|---|
| 1 | https://github.com/settings/pages | Recommended: **Add a domain** → `barreras.codes`, and add the TXT record it shows at your domain registrar. It stops others from using the domain on GitHub Pages |
| 2 | Your domain registrar, DNS for `barreras.codes` | Add a `CNAME` record: name `travelcheck`, value `chrisbarreras.github.io`. If the provider offers a proxy (Cloudflare does), leave it off ("DNS only"): a proxy can change the page, and then its offline copy is refused |
| 3 | A terminal | `nslookup travelcheck.barreras.codes` names `chrisbarreras.github.io`. This can take from minutes to a few hours |
| 4 | https://github.com/chrisbarreras/travel-check/settings/pages | **Custom domain:** `travelcheck.barreras.codes`, **Save**. The site is broken from here until step 6 ends, about 10 minutes |
| 5 | https://github.com/chrisbarreras/travel-check/settings/variables/actions | **New repository variable:** name `SITE_DOMAIN`, value `travelcheck.barreras.codes` |
| 6 | https://github.com/chrisbarreras/travel-check/actions/workflows/web.yml | **Run workflow** on `main`. This puts the site at the new address. Its last step, "Smoke check of the live site", probably fails this time, because the certificate is not ready: that is expected |
| 7 | The Pages settings again | When the certificate is ready (up to a day), tick **Enforce HTTPS**. Installing and the offline copy need HTTPS |
| 8 | The workflow again | **Run workflow** on `main`. Now every step must pass |

**Check:** https://travelcheck.barreras.codes opens the example, a search works, and https://chrisbarreras.github.io/travel-check/ redirects there.

**Undo:** delete the variable `SITE_DOMAIN`, remove the custom domain in the Pages settings, and run the workflow again.

## 2. The data service on the same domain (optional)

The site works without this: the service already accepts pages from the new domain.

| # | Where | What |
|---|---|---|
| 1 | Render dashboard → the service → **Settings** → **Custom Domains** | Add `api.travelcheck.barreras.codes` |
| 2 | Your domain registrar | Add the `CNAME` record that Render shows: name `api.travelcheck`, value `travel-check-api.onrender.com` |
| 3 | Render | **Verify**, and wait for the certificate |
| 4 | https://github.com/chrisbarreras/travel-check/settings/variables/actions | Change `API_BASE` to `https://api.travelcheck.barreras.codes` |
| 5 | https://github.com/chrisbarreras/travel-check/actions/workflows/web.yml | **Run workflow** on `main` |

**Check:** https://api.travelcheck.barreras.codes/v1/health answers, and a search on the site works.

**Undo:** set `API_BASE` back to `https://travel-check-api.onrender.com` and run the workflow.

This is also the time to decide on Render's paid, always-on instance ([roadmap](roadmap.md)): on the free tier, the first search after 15 quiet minutes waits up to a minute.

## 3. Google Play

Needs part 1. The store app is the live site in its own window (a Trusted Web Activity), so it updates with every deploy.

| # | Where | What |
|---|---|---|
| 1 | https://play.google.com/console/signup | Open a developer account ($25, once). Google checks your identity |
| 2 | https://www.pwabuilder.com | Enter `https://travelcheck.barreras.codes`, then **Package for stores** → **Android**. **Package ID:** `codes.barreras.travelcheck` (it can never change). **App name:** Travel Check |
| 3 | Your computer | Keep the downloaded signing key and its passwords somewhere safe and private. Never put them in the repository: it is public |
| 4 | Play Console | **Create app** → Travel Check, free, not a game. Upload the `.aab` file from the package to a testing track |
| 5 | Play Console → the app → **App integrity** → **App signing** | Copy the **SHA-256 certificate fingerprint** of the app signing key |
| 6 | https://github.com/chrisbarreras/travel-check/settings/variables/actions | **New repository variable:** name `ANDROID_CERT_SHA256`, value the fingerprint (`AB:CD:…`, 32 pairs). Several are separated by commas. It is public information, not a secret |
| 7 | https://github.com/chrisbarreras/travel-check/actions/workflows/web.yml | **Run workflow** on `main` |
| 8 | Play Console | Fill in the store listing and the data safety form, then test and publish. Google asks new personal accounts to run a closed test with a number of testers for two weeks first; the Console shows the current rule |

**Check:** https://travelcheck.barreras.codes/.well-known/assetlinks.json shows the package and the fingerprint, and the installed app opens without an address bar.

**Undo:** unpublish the app in the Console and delete the variable.

For the data safety form: the site has no accounts, advertising or analytics. A search sends airport codes, flight numbers and a date to the data service. Text that is pasted, or shared to the app, is read on the device. In two cases a share is sent to the site's host (GitHub Pages), which refuses it and does not use it: when the app was never opened before the share, and when the browser's storage was cleared since. Say so in the form if it asks about data sent off the device.

## 4. Switching the offline part off

If a fault in the offline part ever reaches visitors:
1. At https://github.com/chrisbarreras/travel-check/settings/variables/actions, add the variable `OFFLINE_COPY` with the value `off`.
2. Run the `web` workflow on `main`.

Each visitor's browser fetches the change on their next visit and applies it once all the site's tabs are closed. It deletes the saved copy, and pages and files come from the site as before this feature. Only a small part stays, which keeps shared text on the device: an installed app keeps its share entry, and without that part the text would be sent to the host. Delete the variable and run the workflow again to switch the offline copy back on.
