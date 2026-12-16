// The service worker's rules (specs/009-installable-app contracts/worker.md), as plain functions
// over the browser's caches and fetch, so each rule is unit-tested without a browser.

/** One file of the offline copy (data-model.md, SavedFile). */
export interface SavedFile {
  /** Relative to the site's base address. */
  url: string;
  /** `sha256-…` of the built file: the browser refuses anything else. */
  integrity: string;
  /** True when the address names the content (a hash, or a data version). */
  immutable: boolean;
}

export interface WorkerConfig {
  /** The scope: the site's base address, absolute, ending in "/". */
  base: string;
  /** Names this build's copy. */
  build: string;
  files: readonly SavedFile[];
  /** How long an opening page may go unanswered before the saved one is shown. */
  pageTimeoutMs?: number;
}

export interface WorkerDeps {
  caches: CacheStorage;
  fetch: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
  /** True when the browser asks to save data: then no copy is made. */
  saveData: () => boolean;
}

export const COPY_PREFIX = "travel-check-copy-";
export const SHARE_CACHE = "travel-check-share";
export const SHARE_KEY = "shared-text";
export const PAGE_TIMEOUT_MS = 4_000;
export const MAX_SHARED_CHARS = 20_000;

/** The parts of a request the rules read. */
export interface RequestLike {
  url: string;
  method: string;
  mode: string;
}

/** What the share form holds, as the paste box gets it (data-model.md, SharedText). */
export function sharedText(form: FormData): string {
  const field = (name: string): string => {
    const value = form.get(name);
    return typeof value === "string" ? value.replace(/\r\n?/g, "\n").trim() : "";
  };
  // A link's letters and digits can look like a flight number, so it is used only alone.
  const text = [field("title"), field("text")].filter((t) => t !== "").join("\n");
  return (text || field("url")).slice(0, MAX_SHARED_CHARS);
}

export function createWorker(config: WorkerConfig, deps: WorkerDeps) {
  const copy = `${COPY_PREFIX}${config.build}`;
  const pageTimeout = config.pageTimeoutMs ?? PAGE_TIMEOUT_MS;
  const absolute = (url: string): string => new URL(url, config.base).href;
  const saved = new Map(config.files.map((f) => [absolute(f.url), f]));
  const page = absolute("index.html");

  const fromCopy = async (url: string): Promise<Response | undefined> => {
    // Only this build's copy, and never creating one by asking.
    if (!(await deps.caches.has(copy))) return undefined;
    return (await deps.caches.open(copy)).match(url);
  };

  /** Saves every file of this build, or nothing (contract, Saving 1 to 3). */
  async function install(): Promise<void> {
    if (deps.saveData()) return;
    const fetched = await Promise.all(
      config.files.map(async (f) => {
        const url = absolute(f.url);
        const response = await deps.fetch(url, { integrity: f.integrity, cache: "no-cache" });
        if (!response.ok) throw new Error(`${f.url}: HTTP ${String(response.status)}`);
        return [url, response] as const;
      }),
    );
    const cache = await deps.caches.open(copy);
    try {
      await Promise.all(fetched.map(([url, response]) => cache.put(url, response)));
    } catch (error) {
      await deps.caches.delete(copy); // storage full: no partial copy
      throw error;
    }
  }

  /** Deletes other builds' copies (contract, Saving 4). */
  async function activate(): Promise<void> {
    const names = await deps.caches.keys();
    await Promise.all(
      names
        .filter((n) => n.startsWith(COPY_PREFIX) && n !== copy)
        .map((n) => deps.caches.delete(n)),
    );
  }

  /** Rule 2: the site's page, or the saved one when the site does not answer. */
  async function openPage(request: Request): Promise<Response> {
    const network = deps.fetch(request);
    let timer: ReturnType<typeof setTimeout> | undefined;
    const silence = new Promise<"silence">((resolve) => {
      timer = setTimeout(() => {
        resolve("silence");
      }, pageTimeout);
    });
    try {
      const first = await Promise.race([network, silence]);
      if (first !== "silence" && first.status < 500) return first;
    } catch {
      // Not reachable: the saved page below.
    } finally {
      clearTimeout(timer);
    }
    const own = await fromCopy(page);
    if (own) {
      network.catch(() => undefined); // a late failure has no reader
      return own;
    }
    return network;
  }

  /** Rule 1: keeps the shared text on the device and opens the page that reads it. */
  async function receiveShare(request: Request): Promise<Response> {
    const home = new URL(config.base);
    try {
      const text = sharedText(await request.formData());
      const cache = await deps.caches.open(SHARE_CACHE);
      await cache.put(absolute(SHARE_KEY), new Response(text));
      home.searchParams.set("share", "1");
    } catch {
      // Unreadable or not storable: open the app without it.
    }
    return Response.redirect(home.href, 303);
  }

  /** The answer to a request, or null to leave it to the browser (rule 5). */
  function respond(request: Request | RequestLike): Promise<Response> | null {
    const { url, method, mode } = request;
    if (method === "POST") {
      return url === absolute("share") ? receiveShare(request as Request) : null;
    }
    if (method !== "GET" || !url.startsWith(config.base)) return null;
    if (mode === "navigate") return openPage(request as Request);
    const file = saved.get(url);
    if (!file) return null;
    if (file.immutable) {
      return fromCopy(url).then((own) => own ?? deps.fetch(request as Request));
    }
    return deps.fetch(request as Request).catch(async (error: unknown) => {
      const own = await fromCopy(url);
      if (own) return own;
      throw error;
    });
  }

  return { install, activate, respond };
}
