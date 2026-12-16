// The service-worker parts of the browser's API used here. TypeScript's "webworker" library
// cannot be loaded beside "dom", which the rest of the site needs.
interface ExtendableEvent extends Event {
  waitUntil(promise: Promise<unknown>): void;
}
interface FetchEvent extends ExtendableEvent {
  readonly request: Request;
  respondWith(response: Promise<Response>): void;
}
export interface WorkerScope {
  readonly registration: {
    readonly scope: string;
    readonly installing: unknown;
    readonly waiting: unknown;
  };
  readonly clients: { claim(): Promise<void> };
  readonly caches: CacheStorage;
  readonly navigator: Navigator & { connection?: { saveData?: boolean } };
  fetch: typeof fetch;
  addEventListener(type: "install" | "activate", run: (event: ExtendableEvent) => void): void;
  addEventListener(
    type: "message",
    run: (event: ExtendableEvent & { data: unknown }) => void,
  ): void;
  addEventListener(type: "fetch", run: (event: FetchEvent) => void): void;
}

export const scope = globalThis as unknown as WorkerScope;
