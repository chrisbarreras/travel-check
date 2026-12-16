// The sw.js of a build with OFFLINE_COPY=off (FR-019): it deletes everything the offline part
// stored and removes itself from the browser.
import { scope } from "./events";
import { COPY_PREFIX, SHARE_CACHE } from "./worker";

scope.addEventListener("install", (event) => {
  event.waitUntil(scope.skipWaiting());
});
scope.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const name of await scope.caches.keys()) {
        if (name.startsWith(COPY_PREFIX) || name === SHARE_CACHE) await scope.caches.delete(name);
      }
      await scope.registration.unregister();
    })(),
  );
});
