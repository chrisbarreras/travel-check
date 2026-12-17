// Routes from the API (specs/006 contracts/data-access.md, FR-012, FR-017, FR-018). The API is
// stood in for by fetch functions over files the API itself wrote (tests/fixtures/api/).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ApiRoute, DataVersion, Lookup } from "@contract";
import { apiRouteLoader, apiSearch, type ApiTiming, type Fetch } from "../../src/data/api";
import { routedSource } from "../../src/data/routed";
import { memorySource } from "../../src/data";
import { readdirSync } from "node:fs";
import { join } from "node:path";
import {
  apiFixture,
  apiFixtureDir,
  apiFixture as read,
  committedFiles,
  committedManifest,
} from "../fixtures/committed";
const LIT_BOS = read("routes/LIT-BOS.json") as ApiRoute;
const REVERSE = read("errors/reverse-LGA-LIT.json");
const NOT_COVERED = read("errors/not-covered-SEA-MIA.json");
const VERSION: DataVersion = LIT_BOS.data_version;
const TIMING: ApiTiming = { wakingMs: 1_000, attemptMs: 8_000, retryMs: 5_000, limitMs: 90_000 };

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

/** A fetch that never answers until aborted: a sleeping service. */
const asleep: Fetch = (_url, { signal }) =>
  new Promise((_resolve, reject) => {
    signal.addEventListener("abort", () => {
      reject(new DOMException("aborted", "AbortError"));
    });
  });

function loader(fetchImpl: Fetch, version: DataVersion = VERSION) {
  return apiRouteLoader(
    "https://api.example/",
    () => Promise.resolve({ ok: true, value: version }),
    fetchImpl,
    TIMING,
  );
}

describe("apiRouteLoader: answers", () => {
  it("returns the route and its airports, asking the right address", async () => {
    const calls: string[] = [];
    const result = await loader((url) => {
      calls.push(url);
      return Promise.resolve(json(200, LIT_BOS));
    })("LIT-BOS");
    expect(calls).toEqual(["https://api.example/v1/routes/LIT-BOS"]);
    expect(result.ok && result.value.route.route_id).toBe("LIT-BOS");
    expect(result.ok && result.value.airports.map((a) => a.code)).toEqual(["ATL", "BOS", "LIT"]);
  });

  it("revalidates instead of reusing a cached document (review round 7)", async () => {
    const seen: RequestCache[] = [];
    await loader((_url, init) => {
      seen.push(init.cache);
      return Promise.resolve(json(200, LIT_BOS));
    })("LIT-BOS");
    expect(seen).toEqual(["no-cache"]);
  });

  it("refuses data of another version (FR-012)", async () => {
    const other = { ...VERSION, notes_sha256: "b".repeat(64) };
    const result = await loader(() => Promise.resolve(json(200, LIT_BOS)), other)("LIT-BOS");
    expect(!result.ok && result.error.kind).toBe("version_mismatch");
  });

  it("refuses data that fails the contract or names another route", async () => {
    const broken = { ...LIT_BOS, airports: [] };
    const a = await loader(() => Promise.resolve(json(200, broken)))("LIT-BOS");
    expect(!a.ok && a.error.kind).toBe("unavailable");
    const b = await loader(() => Promise.resolve(json(200, LIT_BOS)))("LIT-ATL");
    expect(!b.ok && b.error.kind).toBe("unavailable");
  });

  it("reports the covered direction and plain not-covered messages (FR-018)", async () => {
    const r = await loader(() => Promise.resolve(json(404, REVERSE)))("LGA-LIT");
    expect(!r.ok && r.error).toMatchObject({ kind: "reverse_covered", reverseRouteId: "LIT-LGA" });
    const n = await loader(() => Promise.resolve(json(404, NOT_COVERED)))("SEA-MIA");
    expect(!n.ok && n.error.kind).toBe("not_covered");
    expect(!n.ok && n.error.message).toMatch(/July 2024 to June 2025/);
  });

  it.each([429, 500])("treats HTTP %i as unavailable at once", async (status) => {
    const result = await loader(() =>
      Promise.resolve(json(status, { error: "starting", message: "x" })),
    )("LIT-BOS");
    expect(!result.ok && result.error.kind).toBe("unavailable");
  });
});

describe("apiRouteLoader: waking (FR-017)", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("says it is waking after one second of silence, once (SC-005)", async () => {
    const onWaking = vi.fn();
    const pending = loader(asleep)("LIT-BOS", onWaking);
    await vi.advanceTimersByTimeAsync(999);
    expect(onWaking).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);
    expect(onWaking).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(30_000); // timeouts and retries add no more calls
    expect(onWaking).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(90_000);
    await pending;
  });

  it("never says waking when the answer comes within a second", async () => {
    const onWaking = vi.fn();
    const fast: Fetch = () =>
      new Promise((resolve) =>
        setTimeout(() => {
          resolve(json(200, LIT_BOS));
        }, 500),
      );
    const pending = loader(fast)("LIT-BOS", onWaking);
    await vi.advanceTimersByTimeAsync(2_000);
    expect((await pending).ok).toBe(true);
    expect(onWaking).not.toHaveBeenCalled();
  });

  it("tells the caller it is waking, retries, and returns the route when it answers", async () => {
    let calls = 0;
    const onWaking = vi.fn();
    const fetchImpl: Fetch = (url, init) => {
      calls += 1;
      return calls < 3 ? asleep(url, init) : Promise.resolve(json(200, LIT_BOS));
    };
    const pending = loader(fetchImpl)("LIT-BOS", onWaking);
    await vi.advanceTimersByTimeAsync(8_000); // first attempt times out
    expect(onWaking).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(5_000 + 8_000 + 5_000);
    const result = await pending;
    expect(result.ok).toBe(true);
    expect(calls).toBe(3);
  });

  it("counts a body that stalls after the headers as no answer (review round 4)", async () => {
    const stalled: Fetch = (_url, { signal }) =>
      Promise.resolve({
        status: 200,
        ok: true,
        json: () =>
          new Promise((_resolve, reject) => {
            signal.addEventListener("abort", () => {
              reject(new DOMException("aborted", "AbortError"));
            });
          }),
      } as unknown as Response);
    const onWaking = vi.fn();
    const pending = loader(stalled)("LIT-BOS", onWaking);
    await vi.advanceTimersByTimeAsync(120_000);
    const result = await pending;
    expect(!result.ok && result.error.kind).toBe("unavailable");
    expect(onWaking).toHaveBeenCalled();
  });

  it("retries while the host answers 502, 503 or 504", async () => {
    const statuses = [503, 502, 504, 200];
    const fetchImpl: Fetch = () => {
      const status = statuses.shift() ?? 200;
      return Promise.resolve(
        status === 200 ? json(200, LIT_BOS) : json(status, { error: "starting", message: "x" }),
      );
    };
    const pending = loader(fetchImpl)("LIT-BOS");
    await vi.advanceTimersByTimeAsync(15_000);
    expect((await pending).ok).toBe(true);
  });

  it("gives up as unavailable after 90 seconds", async () => {
    const onWaking = vi.fn();
    const pending = loader(asleep)("LIT-BOS", onWaking);
    await vi.advanceTimersByTimeAsync(120_000);
    const result = await pending;
    expect(!result.ok && result.error.kind).toBe("unavailable");
    expect(onWaking).toHaveBeenCalled();
  });
});

describe("routedSource", () => {
  const files = committedFiles();

  it("serves showcase routes from the files without asking the API (FR-016)", async () => {
    const api = vi.fn();
    const source = routedSource(memorySource(files), undefined, api);
    const result = await source.getRoute("LIT-LGA");
    expect(result.ok).toBe(true);
    expect(api).not.toHaveBeenCalled();
  });

  it("asks the API for any other well-formed route", async () => {
    const api = vi.fn(() =>
      Promise.resolve({
        ok: true as const,
        value: { route: LIT_BOS.route, airports: LIT_BOS.airports },
      }),
    );
    const source = routedSource(memorySource(files), undefined, api);
    const onWaking = vi.fn();
    const result = await source.getRoute("LIT-BOS", onWaking);
    expect(result.ok).toBe(true);
    expect(api).toHaveBeenCalledWith("LIT-BOS", onWaking);
  });

  it("says only what it knows without an API, and not covered for a malformed id", async () => {
    const none = routedSource(memorySource(files), undefined);
    const a = await none.getRoute("LIT-BOS");
    expect(!a.ok && a.error.kind).toBe("no_service");
    const api = vi.fn();
    const withApi = routedSource(memorySource(files), undefined, api);
    const b = await withApi.getRoute("lit-bos");
    expect(!b.ok && b.error.kind).toBe("not_covered");
    expect(api).not.toHaveBeenCalled();
  });
});

describe("the API fixture files (review round 2)", () => {
  it("carry the committed manifest's data version, so the browser tests exercise real loads", () => {
    const m = committedManifest();
    for (const name of readdirSync(join(apiFixtureDir, "routes"))) {
      const route = apiFixture(`routes/${name}`) as ApiRoute;
      expect(route.data_version, name).toEqual({
        code_version: m.code_version,
        git_commit: m.git_commit,
        config_sha256: m.config_sha256,
        notes_sha256: m.notes_sha256,
      });
    }
  });
});

// --- Search endpoints (specs/007-route-search contracts/api.md) ------------------------

describe("apiSearch", () => {
  const AIRPORTS = read("airports.json");
  const FOUND = read("lookup/DL1565,DL557.json") as Lookup;
  const search = (fetchImpl: Fetch, version: DataVersion = VERSION) =>
    apiSearch(
      "https://api.example/",
      () => Promise.resolve({ ok: true, value: version }),
      fetchImpl,
      TIMING,
    );

  it("loads and checks the airports", async () => {
    const calls: string[] = [];
    const got = await search((url) => {
      calls.push(url);
      return Promise.resolve(json(200, AIRPORTS));
    }).airports();
    expect(calls).toEqual(["https://api.example/v1/airports"]);
    expect(got.ok && got.value.airports.length).toBeGreaterThan(0);
  });

  it("asks for a lookup with the numbers and date", async () => {
    const calls: string[] = [];
    const got = await search((url) => {
      calls.push(url);
      return Promise.resolve(json(200, FOUND));
    }).lookup(["DL1565", "DL557"], "2025-03-14");
    expect(calls).toEqual(["https://api.example/v1/lookup?flights=DL1565,DL557&date=2025-03-14"]);
    expect(got.ok && got.value.outcome).toBe("found");
  });

  it("asks for trips with two stops (specs/010)", async () => {
    const calls: string[] = [];
    const answering = (name: string) =>
      search((url) => {
        calls.push(url);
        return Promise.resolve(json(200, read(`two-stop/${name}.json`)));
      });
    const found = await answering("lookup/DL8201,DL8202,DL8203").twoStopLookup?.(
      ["DL8201", "DL8202", "DL8203"],
      "2025-03-14",
    );
    expect(found?.ok && found.value.outcome).toBe("found");
    const pair = await answering("routes/LIT-LGA").twoStopRoute?.("LIT", "LGA");
    expect(pair?.ok && pair.value.total).toBe(2);
    const airports = await answering("airports").twoStopAirports?.();
    expect(airports?.ok).toBe(true);
    expect(calls).toEqual([
      "https://api.example/v1/two-stop/lookup?flights=DL8201,DL8202,DL8203&date=2025-03-14",
      "https://api.example/v1/two-stop/routes/LIT-LGA",
      "https://api.example/v1/two-stop/airports",
    ]);
  });

  it("refuses another data version or a broken answer", async () => {
    const other = { ...VERSION, git_commit: "other" };
    const a = await search(() => Promise.resolve(json(200, FOUND)), other).lookup(["DL1"], null);
    expect(!a.ok && a.error.kind).toBe("version_mismatch");
    const b = await search(() => Promise.resolve(json(200, { ...FOUND, outcome: "maybe" }))).lookup(
      ["DL1"],
      null,
    );
    expect(!b.ok && b.error.kind).toBe("unavailable");
    const c = await search(() =>
      Promise.resolve(json(400, { error: "bad_request", message: "x" })),
    ).lookup(["DL1"], null);
    expect(!c.ok && c.error.kind).toBe("unavailable");
  });

  describe("while the service wakes", () => {
    beforeEach(() => {
      vi.useFakeTimers();
    });
    afterEach(() => {
      vi.useRealTimers();
    });

    it("says it is waking after a second and gives up at the limit", async () => {
      const onWaking = vi.fn();
      const pending = search(asleep).airports(onWaking);
      await vi.advanceTimersByTimeAsync(1_000);
      expect(onWaking).toHaveBeenCalledTimes(1);
      await vi.advanceTimersByTimeAsync(TIMING.limitMs);
      const got = await pending;
      expect(!got.ok && got.error.kind).toBe("unavailable");
    });
  });
});

describe("without a connection (specs/009 FR-007)", () => {
  it("answers offline at once, without a request or a waking message", async () => {
    vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    const fetchImpl = vi.fn<Fetch>();
    const onWaking = vi.fn();
    expect(await loader(fetchImpl)("LIT-BOS", onWaking)).toMatchObject({
      ok: false,
      error: { kind: "offline" },
    });
    const search = apiSearch(
      "https://api.example",
      () => Promise.resolve({ ok: true, value: VERSION }),
      fetchImpl,
      TIMING,
    );
    expect(await search.airports(onWaking)).toMatchObject({ error: { kind: "offline" } });
    expect(fetchImpl).not.toHaveBeenCalled();
    expect(onWaking).not.toHaveBeenCalled();
  });

  it.each([
    ["the pause between attempts", () => Promise.resolve(new Response("", { status: 503 }))],
    ["a request without an answer", asleep],
  ])("answers at once when the connection drops during %s", async (_name, answer) => {
    vi.useFakeTimers();
    try {
      const online = vi.spyOn(navigator, "onLine", "get").mockReturnValue(true);
      const fetchImpl = vi.fn<Fetch>(answer);
      const pending = loader(fetchImpl)("LIT-BOS");
      await vi.advanceTimersByTimeAsync(1_000);
      online.mockReturnValue(false);
      window.dispatchEvent(new Event("offline"));
      expect(await pending).toMatchObject({ error: { kind: "offline" } }); // no timer advanced
      expect(fetchImpl).toHaveBeenCalledTimes(1);
      expect(vi.getTimerCount()).toBe(0);
    } finally {
      vi.useRealTimers();
    }
  });

  it("stops waiting when the connection drops during a request", async () => {
    const online = vi.spyOn(navigator, "onLine", "get").mockReturnValue(true);
    const fetchImpl = vi.fn<Fetch>(() => {
      online.mockReturnValue(false);
      return Promise.reject(new TypeError("Failed to fetch"));
    });
    expect(await loader(fetchImpl)("LIT-BOS")).toMatchObject({ error: { kind: "offline" } });
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });
});
