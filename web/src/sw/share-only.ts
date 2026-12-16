// The sw.js of a build with OFFLINE_COPY=off (FR-019): it deletes every offline copy and then
// only receives shared text. An installed app keeps its share entry, so without any worker the
// next share would be sent to the site's host (FR-010; review round 1).
import { scope } from "./events";
import { COPY_PREFIX, createWorker, SAVE_MESSAGE } from "./worker";

const worker = createWorker(
  { base: scope.registration.scope, build: "off", files: [] },
  {
    caches: scope.caches,
    fetch: (input, init) => scope.fetch(input, init),
    saveData: () => true,
    newerPending: () => false,
  },
);

// It takes over as every new version does, when the site's pages are closed. Taking over at once
// (skipWaiting) left about 1 in 20 page openings unanswered in Chromium while it happened.
async function deleteCopies(): Promise<void> {
  for (const name of await scope.caches.keys()) {
    if (name.startsWith(COPY_PREFIX)) await scope.caches.delete(name);
  }
}
scope.addEventListener("activate", (event) => {
  event.waitUntil(deleteCopies().then(() => scope.clients.claim()));
});
// Again after each page load: the worker this one replaced may have been saving its copy
// while it was being replaced.
scope.addEventListener("message", (event) => {
  if (event.data === SAVE_MESSAGE) event.waitUntil(deleteCopies());
});
scope.addEventListener("fetch", (event) => {
  const { method, mode, url } = event.request;
  // The page a share opens too: kept text is deleted when the site has moved (worker.ts).
  const ofShare =
    method === "POST" || (mode === "navigate" && new URL(url).searchParams.has("share"));
  const answer = ofShare ? worker.respond(event.request) : null;
  if (answer) event.respondWith(answer);
});
