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
  /** True while a newer build's worker is being installed or waits to take over. */
  newerPending: () => boolean;
}

export const COPY_PREFIX = "travel-check-copy-";
export const SHARE_CACHE = "travel-check-share";
export const SHARE_KEY = "shared-text";
/** What the page sends after loading, so a missing copy is saved. */
export const SAVE_MESSAGE = "save-offline-copy";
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

  /** This build's copy first, then the others: a page can be of a newer or older build than
   * the worker that answers it (contract, rule 3; review round 1). */
  const copyNames = async (): Promise<string[]> => {
    const names = (await deps.caches.keys()).filter((n) => n.startsWith(COPY_PREFIX));
    return names.includes(copy) ? [copy, ...names.filter((n) => n !== copy)] : names;
  };
  const fromCopies = async (url: string): Promise<Response | undefined> => {
    for (const name of await copyNames()) {
      const found = await (await deps.caches.open(name)).match(url);
      if (found) return found;
    }
    return undefined;
  };
  const hasOwnCopy = async (): Promise<boolean> =>
    (await deps.caches.has(copy)) &&
    (await (await deps.caches.open(copy)).match(page)) !== undefined;

  /** Addresses that name their content, of any build: the same address is the same file. */
  const namesContent = (url: string): boolean =>
    saved.get(url)?.immutable === true ||
    url.startsWith(absolute("assets/")) ||
    (url.startsWith(absolute("data/")) && new URL(url).searchParams.has("v"));

  async function fetchSaved(f: SavedFile): Promise<readonly [string, Response]> {
    const url = absolute(f.url);
    const response = await deps.fetch(url, { integrity: f.integrity, cache: "no-cache" });
    if (!response.ok) throw new Error(`${f.url}: HTTP ${String(response.status)}`);
    return [url, response];
  }

  /** Saves every file of this build, or nothing (contract, Saving 1 to 3). */
  async function install(): Promise<void> {
    if (deps.saveData()) return;
    // The page alone first: when the site has moved on to another build, stop there.
    const first = config.files.filter((f) => absolute(f.url) === page);
    const pages = await Promise.all(first.map(fetchSaved));
    const rest = await Promise.all(
      config.files.filter((f) => absolute(f.url) !== page).map(fetchSaved),
    );
    const cache = await deps.caches.open(copy);
    try {
      await Promise.all(rest.map(([url, response]) => cache.put(url, response)));
      // The page last: a copy that has its page is complete.
      for (const [url, response] of pages) await cache.put(url, response);
    } catch (error) {
      await deps.caches.delete(copy); // storage full: no partial copy
      throw error;
    }
  }

  let saving: Promise<void> | undefined;
  /** Saves the copy on a later visit when the install left it out (data saver was on). */
  async function saveMissing(): Promise<void> {
    if (!(await hasOwnCopy())) {
      saving ??= install().finally(() => {
        saving = undefined;
      });
      await saving.catch(() => undefined); // tried again on the next visit
    }
    await cleanUp();
  }

  /** Deletes other builds' copies once this build has its own (contract, Saving 4), unless
   * one of them can be a newer worker's: that one cleans up when it takes over. */
  async function cleanUp(): Promise<void> {
    if (!(await hasOwnCopy())) return;
    const others = (await copyNames()).filter((n) => n !== copy);
    if (deps.newerPending()) return; // asked after listing: a copy listed later is not deleted
    await Promise.all(others.map((n) => deps.caches.delete(n)));
  }

  /** Rules 2 and 4: the site's answer, or the saved file when the site fails or is silent. */
  async function siteFirst(network: Promise<Response>, savedUrl: string): Promise<Response> {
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
      // Not reachable: the saved file below.
    } finally {
      clearTimeout(timer);
    }
    const own = await fromCopies(savedUrl);
    if (own) {
      network.catch(() => undefined); // a late failure has no reader
      return own;
    }
    return network;
  }

  /** Rule 2. */
  async function openPage(request: Request): Promise<Response> {
    // Past the HTTP cache: for some minutes after a deploy it can hold the previous page, whose
    // scripts are gone from the site and, once this worker started, from the copies (review
    // round 2).
    const answer = await siteFirst(deps.fetch(request, { cache: "no-cache" }), page);
    // The site has moved to another address, whose page cannot read the text kept here.
    if (answer.type === "opaqueredirect" && new URL(request.url).searchParams.has("share"))
      await deps.caches.delete(SHARE_CACHE);
    return answer;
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
    if (namesContent(url)) {
      return fromCopies(url).then((own) => own ?? deps.fetch(request as Request));
    }
    if (!saved.has(url)) return null;
    return siteFirst(deps.fetch(request as Request), url);
  }

  return { install, activate: cleanUp, saveMissing, respond };
}
