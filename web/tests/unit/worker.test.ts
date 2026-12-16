// The service worker's rules (specs/009-installable-app contracts/worker.md), over stand-in
// caches and fetch. The built worker is tested in a real browser by tests/e2e/pwa.spec.ts.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { parseTrip } from "../../src/search/parse";
import { TRIP_TEXTS } from "../fixtures/trip-texts";
import {
  COPY_PREFIX,
  createWorker,
  MAX_SHARED_CHARS,
  type SavedFile,
  SHARE_CACHE,
  sharedText,
} from "../../src/sw/worker";

const BASE = "https://site.example/travel-check/";
const FILES: SavedFile[] = [
  { url: "index.html", integrity: "sha256-page", immutable: false },
  { url: "assets/index-abc.js", integrity: "sha256-js", immutable: true },
  { url: "data/showcase/index.json?v=one", integrity: "sha256-data", immutable: true },
  { url: "basemap-style.json", integrity: "sha256-style", immutable: false },
];

/** Cache Storage in memory: the parts the worker uses. */
function memoryCaches() {
  const stores = new Map<string, Map<string, Response>>();
  const storage = {
    has: (name: string) => Promise.resolve(stores.has(name)),
    keys: () => Promise.resolve([...stores.keys()]),
    delete: (name: string) => Promise.resolve(stores.delete(name)),
    open: (name: string) => {
      const store = stores.get(name) ?? new Map<string, Response>();
      stores.set(name, store);
      return Promise.resolve({
        match: (url: string) => Promise.resolve(store.get(url)?.clone()),
        put: (url: string, response: Response) => {
          store.set(url, response);
          return Promise.resolve();
        },
      });
    },
  } as unknown as CacheStorage;
  return { stores, storage };
}

let memory: ReturnType<typeof memoryCaches>;
let network: ReturnType<
  typeof vi.fn<(input: RequestInfo | URL, init?: RequestInit) => Promise<Response>>
>;
let saveData: boolean;
let newerPending: boolean;

const urlOf = (input: RequestInfo | URL): string =>
  typeof input === "string" ? input : input instanceof URL ? input.href : input.url;

function worker(build = "one", files = FILES, pageTimeoutMs = 4_000) {
  return createWorker(
    { base: BASE, build, files, pageTimeoutMs },
    {
      caches: memory.storage,
      fetch: network,
      saveData: () => saveData,
      newerPending: () => newerPending,
    },
  );
}
const request = (path: string, method = "GET", mode = "cors"): Request =>
  ({ url: new URL(path, BASE).href, method, mode }) as Request;
const get = (path: string) => request(path);
const open = (path: string) => request(path, "GET", "navigate");
const offline = () => Promise.reject(new TypeError("Failed to fetch"));

beforeEach(() => {
  memory = memoryCaches();
  network = vi.fn((input) => Promise.resolve(new Response(`network ${urlOf(input)}`)));
  saveData = false;
  newerPending = false;
});

describe("saving (contract, Saving)", () => {
  it("fetches every file with its checksum, past the HTTP cache, the page first", async () => {
    await worker().install();
    expect(network.mock.calls.map(([url, init]) => [url, init])).toEqual(
      FILES.map((f) => [BASE + f.url, { integrity: f.integrity, cache: "no-cache" }]),
    );
    // Stored last: a copy that has its page is complete.
    expect([...(memory.stores.get(`${COPY_PREFIX}one`)?.keys() ?? [])]).toEqual(
      [...FILES.slice(1), ...FILES.slice(0, 1)].map((f) => BASE + f.url),
    );
  });

  it("stops after the page when the site has moved on to another build", async () => {
    network.mockImplementation(offline);
    await expect(worker().install()).rejects.toThrow();
    expect(network).toHaveBeenCalledTimes(1);
  });

  it("saves a missing copy on a later visit, once data saver is off", async () => {
    saveData = true;
    const w = worker();
    await w.install();
    await w.saveMissing();
    expect(network).not.toHaveBeenCalled();
    saveData = false;
    await Promise.all([w.saveMissing(), w.saveMissing()]);
    expect(network).toHaveBeenCalledTimes(FILES.length);
    await w.saveMissing();
    expect(network).toHaveBeenCalledTimes(FILES.length);
    expect(memory.stores.has(`${COPY_PREFIX}one`)).toBe(true);
  });

  it("keeps the earlier copy, and uses it, while its own is missing (data saver)", async () => {
    await worker("one").install();
    saveData = true;
    await worker("two").install();
    await worker("two").activate();
    expect([...memory.stores.keys()]).toEqual([`${COPY_PREFIX}one`]);
    network.mockImplementation(offline);
    expect(await (await worker("two").respond(open("./")))?.text()).toBe(
      `network ${BASE}index.html`,
    );
  });

  it("deletes the earlier copy once its own is saved late (review round 2)", async () => {
    await worker("one").install();
    await worker("two").saveMissing();
    expect([...memory.stores.keys()]).toEqual([`${COPY_PREFIX}two`]);
  });

  it("never deletes the copy of a newer worker that waits", async () => {
    await worker("one").install();
    await worker("two").install();
    newerPending = true;
    await worker("one").saveMissing();
    await worker("one").activate();
    expect(memory.stores.size).toBe(2);
  });

  it.each([
    ["a file that does not match its checksum", offline],
    ["a missing file", () => Promise.resolve(new Response("", { status: 404 }))],
  ])("stores nothing after %s", async (_name, answer) => {
    network.mockImplementation((input) =>
      urlOf(input).endsWith("basemap-style.json") ? answer() : Promise.resolve(new Response("ok")),
    );
    await expect(worker().install()).rejects.toThrow();
    expect(memory.stores.size).toBe(0);
  });

  it("keeps no partial copy when the storage is full", async () => {
    const real = memory.storage.open.bind(memory.storage);
    memory.storage.open = async (name) => {
      const cache = await real(name);
      const put = cache.put.bind(cache);
      cache.put = (url, response) =>
        (url as string).includes("data/")
          ? Promise.reject(new DOMException("full", "QuotaExceededError"))
          : put(url, response);
      return cache;
    };
    await expect(worker().install()).rejects.toThrow("full");
    expect(memory.stores.size).toBe(0);
  });

  it("saves nothing when the browser asks to save data, and still installs", async () => {
    saveData = true;
    await worker().install();
    expect(network).not.toHaveBeenCalled();
    expect(memory.stores.size).toBe(0);
  });

  it("deletes other builds' copies, and nothing else, when it starts", async () => {
    await worker("one").install();
    await worker("two").install();
    await memory.storage.open("another-site-of-this-host");
    await memory.storage.open(SHARE_CACHE);
    await worker("two").activate();
    expect([...memory.stores.keys()].sort()).toEqual(
      ["another-site-of-this-host", `${COPY_PREFIX}two`, SHARE_CACHE].sort(),
    );
  });
});

describe("opening a page (rule 2)", () => {
  const body = async (answer: Promise<Response> | null) => (await answer)?.text();

  it("asks the site past the HTTP cache (review round 2)", async () => {
    const page = open("./");
    await worker().respond(page);
    expect(network).toHaveBeenCalledWith(page, { cache: "no-cache" });
  });

  it("comes from the site when it answers, even with a saved copy", async () => {
    await worker().install();
    expect(await body(worker().respond(open("?route=LIT-LGA")))).toBe(
      `network ${BASE}?route=LIT-LGA`,
    );
  });

  it.each(["./", "?route=LIT-LGA", "check/?flights=DL988,DL1497", "check"])(
    "is the saved page without a connection: %s",
    async (path) => {
      await worker().install();
      network.mockImplementation(offline);
      expect(await body(worker().respond(open(path)))).toBe(`network ${BASE}index.html`);
    },
  );

  it("is the saved page when the site fails, and the site's own page for a 404", async () => {
    await worker().install();
    network.mockResolvedValueOnce(new Response("down", { status: 503 }));
    expect(await body(worker().respond(open("./")))).toBe(`network ${BASE}index.html`);
    network.mockResolvedValueOnce(new Response("no such page", { status: 404 }));
    expect(await body(worker().respond(open("nothing-here")))).toBe("no such page");
  });

  it("is the saved page after 4 seconds of silence, and not before", async () => {
    await worker().install();
    vi.useFakeTimers();
    try {
      network.mockImplementation(() => new Promise(() => undefined));
      let answered = false;
      const answer = worker().respond(open("./"));
      void answer?.then(() => (answered = true));
      await vi.advanceTimersByTimeAsync(3_999);
      expect(answered).toBe(false);
      await vi.advanceTimersByTimeAsync(1);
      expect(await body(answer)).toBe(`network ${BASE}index.html`);
    } finally {
      vi.useRealTimers();
    }
  });

  it("without a copy, is whatever the network gives: an answer, a failure or a late page", async () => {
    network.mockResolvedValueOnce(new Response("down", { status: 503 }));
    expect(await body(worker().respond(open("./")))).toBe("down");
    network.mockImplementationOnce(offline);
    await expect(worker().respond(open("./"))).rejects.toThrow("Failed to fetch");
    network.mockImplementationOnce(
      () =>
        new Promise((resolve) =>
          setTimeout(() => {
            resolve(new Response("late"));
          }, 30),
        ),
    );
    expect(await body(worker("one", FILES, 5).respond(open("./")))).toBe("late");
    expect(memory.stores.size).toBe(0); // asking never creates an empty copy
  });
});

describe("files (rules 3 to 5)", () => {
  it("serves a file whose address names its content from the copy", async () => {
    await worker().install();
    network.mockClear();
    const answer = await worker().respond(get("assets/index-abc.js"));
    expect(await answer?.text()).toBe(`network ${BASE}assets/index-abc.js`);
    expect(network).not.toHaveBeenCalled();
  });

  it("never answers another data version with a saved file (FR-003)", async () => {
    await worker().install();
    network.mockImplementation(offline);
    await expect(worker().respond(get("data/showcase/index.json?v=two"))).rejects.toThrow();
    expect(worker().respond(get("data/showcase/index.json"))).toBeNull();
  });

  it("answers a newer page from the newer copy while it still waits to take over", async () => {
    await worker("one").install();
    const newer = FILES.map((f) => ({ ...f, url: f.url.replace("v=one", "v=two") }));
    await worker("two", newer).install();
    network.mockImplementation(offline);
    const answer = await worker("one").respond(get("data/showcase/index.json?v=two"));
    expect(await answer?.text()).toBe(`network ${BASE}data/showcase/index.json?v=two`);
  });

  it("uses the network for a saved file that is missing", async () => {
    network.mockResolvedValueOnce(new Response("fresh"));
    expect(await (await worker().respond(get("assets/index-abc.js")))?.text()).toBe("fresh");
  });

  it("asks the network first for the map style, then the copy", async () => {
    await worker().install();
    network.mockResolvedValueOnce(new Response("newer style"));
    expect(await (await worker().respond(get("basemap-style.json")))?.text()).toBe("newer style");
    network.mockImplementation(offline);
    expect(await (await worker().respond(get("basemap-style.json")))?.text()).toBe(
      `network ${BASE}basemap-style.json`,
    );
    network.mockResolvedValueOnce(new Response("down", { status: 503 }));
    expect(await (await worker().respond(get("basemap-style.json")))?.text()).toBe(
      `network ${BASE}basemap-style.json`,
    );
    network.mockImplementationOnce(() => new Promise(() => undefined));
    expect(await (await worker("one", FILES, 5).respond(get("basemap-style.json")))?.text()).toBe(
      `network ${BASE}basemap-style.json`,
    );
    memory.stores.clear();
    await expect(worker().respond(get("basemap-style.json"))).rejects.toThrow("Failed to fetch");
  });

  it.each([
    get("https://travel-check-api.example/v1/airports"),
    get("https://tiles.example/planet"),
    get("https://site.example/another-site/"),
    request("assets/index-abc.js", "HEAD"),
    request("check", "POST"),
    request("https://elsewhere.example/share", "POST"),
  ])("leaves other requests alone: $method $url", (other) => {
    expect(worker().respond(other)).toBeNull();
    expect(network).not.toHaveBeenCalled();
  });
});

describe("shared text (rule 1)", () => {
  const form = (fields: Record<string, string>) => {
    const data = new FormData();
    for (const [name, value] of Object.entries(fields)) data.append(name, value);
    return data;
  };
  const share = (formData: () => Promise<FormData>) =>
    worker().respond({
      url: `${BASE}share`,
      method: "POST",
      mode: "navigate",
      formData,
    });

  it("keeps the text on the device and opens the page without it in the address", async () => {
    const answer = await share(() => Promise.resolve(form({ text: "DL 988 for Ann Example" })));
    expect(answer?.status).toBe(303);
    expect(answer?.headers.get("Location")).toBe(`${BASE}?share=1`);
    expect(network).not.toHaveBeenCalled();
    const kept = memory.stores.get(SHARE_CACHE)?.get(`${BASE}shared-text`);
    expect(await kept?.text()).toBe("DL 988 for Ann Example");
  });

  it("opens the app without the text when it cannot be read", async () => {
    const answer = await share(() => Promise.reject(new TypeError("bad form")));
    expect(answer?.headers.get("Location")).toBe(BASE);
    expect(network).not.toHaveBeenCalled();
  });

  it("joins title and text, and uses a link only when it is alone", () => {
    const url = "https://air.example/trip/DL1234";
    expect(sharedText(form({ title: "Your trip", text: " DL 988\r\nDL 1497 ", url }))).toBe(
      "Your trip\nDL 988\nDL 1497",
    );
    expect(sharedText(form({ title: "", url }))).toBe(url);
    expect(sharedText(form({}))).toBe("");
  });

  it.each(TRIP_TEXTS)("reads the same shared as pasted (SC-004): $name", ({ text }) => {
    // A form sends line ends as CRLF, as phones do.
    const shared = sharedText(form({ text: text.replace(/\n/g, "\r\n") }));
    expect(parseTrip(shared)).toEqual(parseTrip(text));
  });

  it("ignores files and cuts very long text", () => {
    const data = form({ text: "x".repeat(MAX_SHARED_CHARS + 5) });
    data.append("title", new File(["DL 1"], "trip.txt"));
    expect(sharedText(data)).toBe("x".repeat(MAX_SHARED_CHARS));
  });
});
