// Connects the rules of worker.ts to the browser's events. Built into sw.js by build/pwa.ts,
// which fills in the build's name and saved files.
import { scope } from "./events";
import { createWorker, SAVE_MESSAGE, type SavedFile } from "./worker";

declare const __BUILD__: string;
declare const __SAVED_FILES__: SavedFile[];

const worker = createWorker(
  { base: scope.registration.scope, build: __BUILD__, files: __SAVED_FILES__ },
  {
    caches: scope.caches,
    fetch: (input, init) => scope.fetch(input, init),
    saveData: () => scope.navigator.connection?.saveData === true,
    newerPending: () => scope.registration.installing != null || scope.registration.waiting != null,
  },
);

scope.addEventListener("install", (event) => {
  event.waitUntil(worker.install());
});
scope.addEventListener("activate", (event) => {
  // Taking over the open page lets the first visit use the copy at once.
  event.waitUntil(worker.activate().then(() => scope.clients.claim()));
});
scope.addEventListener("message", (event) => {
  if (event.data === SAVE_MESSAGE) event.waitUntil(worker.saveMissing());
});
scope.addEventListener("fetch", (event) => {
  const answer = worker.respond(event.request);
  if (answer) event.respondWith(answer);
});
