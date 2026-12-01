// Routes from the Travel Check API (specs/006-risk-api contracts/data-access.md, research R9).
// The free hosting tier sleeps when idle, so a first request can take up to about a minute:
// while it wakes, the caller is told (to show a message) and the request is retried. No
// number is ever passed on before it is validated and its data version checked.
import type { DataVersion } from "@contract";
import type { OnWaking, Result, RouteData } from "./types";
import { checkApiError, checkApiRoute } from "./validate";

export interface ApiTiming {
  /** How long without an answer before the caller is told the service is waking (SC-005). */
  wakingMs: number;
  /** How long one attempt may take before it counts as "still waking". */
  attemptMs: number;
  /** Pause between attempts while waking. */
  retryMs: number;
  /** Give up after this long since the first attempt. */
  limitMs: number;
}

export const API_TIMING: ApiTiming = {
  wakingMs: 1_000,
  attemptMs: 8_000,
  retryMs: 5_000,
  limitMs: 90_000,
};

export type Fetch = (
  url: string,
  init: { signal: AbortSignal; cache: RequestCache },
) => Promise<Response>;

type Attempt =
  | { kind: "response"; response: Response; body: unknown; parsed: boolean }
  | { kind: "no_answer"; detail: string };

/** Statuses that mean the service is still starting, as a sleeping host answers. */
const STARTING = new Set([502, 503, 504]);

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function attempt(fetchImpl: Fetch, url: string, ms: number): Promise<Attempt> {
  const controller = new AbortController();
  const timer = setTimeout(() => {
    controller.abort();
  }, ms);
  try {
    // Revalidate: after a data update a cached document from the old build would be refused
    // as another version until the cache expired (review round 7).
    const response = await fetchImpl(url, { signal: controller.signal, cache: "no-cache" });
    // Read the body inside the same time limit: a host that sends headers and then stalls
    // counts as not answering (review round 4).
    let body: unknown = undefined;
    let parsed = true;
    try {
      body = await response.json();
    } catch (error) {
      if (controller.signal.aborted) throw error;
      parsed = false;
    }
    return { kind: "response", response, body, parsed };
  } catch (error) {
    return { kind: "no_answer", detail: String(error) };
  } finally {
    clearTimeout(timer);
  }
}

function sameVersion(a: DataVersion, b: DataVersion): boolean {
  return (
    a.code_version === b.code_version &&
    a.git_commit === b.git_commit &&
    a.config_sha256 === b.config_sha256 &&
    a.notes_sha256 === b.notes_sha256
  );
}

export type ApiRouteLoader = (routeId: string, onWaking?: OnWaking) => Promise<Result<RouteData>>;

/**
 * Loads one route from `GET {apiBase}/v1/routes/{id}`. `expected` gives the data version of
 * the static files already shown; API data with another version is refused (FR-012).
 */
export function apiRouteLoader(
  apiBase: string,
  expected: () => Promise<Result<DataVersion>>,
  fetchImpl: Fetch = (url, init) => fetch(url, init),
  timing: ApiTiming = API_TIMING,
): ApiRouteLoader {
  const base = apiBase.replace(/\/+$/, "");
  return async (routeId, onWaking) => {
    const file = `/v1/routes/${routeId}`;
    const fail = (kind: "unavailable" | "not_covered", detail: string): Result<RouteData> => ({
      ok: false,
      error: { kind, file, detail },
    });
    const started = Date.now();
    // A sleeping host holds the first request while it wakes: say so after a second of
    // silence, not only when the attempt times out (SC-005, review round 1).
    let waking = false;
    const wake = () => {
      if (!waking) {
        waking = true;
        onWaking?.();
      }
    };
    const silence = setTimeout(wake, timing.wakingMs);
    try {
      return await load();
    } finally {
      clearTimeout(silence);
    }

    async function load(): Promise<Result<RouteData>> {
      for (;;) {
        const tried = await attempt(fetchImpl, `${base}${file}`, timing.attemptMs);
        const starting = tried.kind === "response" && STARTING.has(tried.response.status);
        if (tried.kind === "no_answer" || starting) {
          if (Date.now() - started + timing.retryMs >= timing.limitMs) {
            return fail("unavailable", "the data service did not answer in time");
          }
          wake();
          await sleep(timing.retryMs);
          continue;
        }
        const { response, body } = tried;
        if (!tried.parsed) return fail("unavailable", "the answer is not JSON");
        if (response.status === 404 || response.status === 400) {
          const err = checkApiError(file, body);
          if (!err.ok) return fail("unavailable", err.error.detail);
          if (err.value.error === "reverse_covered" && err.value.reverse_route_id) {
            return {
              ok: false,
              error: {
                kind: "reverse_covered",
                file,
                detail: err.value.message,
                reverseRouteId: err.value.reverse_route_id,
              },
            };
          }
          return {
            ok: false,
            error: {
              kind: "not_covered",
              file,
              detail: err.value.message,
              message: err.value.message,
            },
          };
        }
        if (!response.ok) return fail("unavailable", `HTTP ${String(response.status)}`);
        const checked = checkApiRoute(file, body);
        if (!checked.ok) return fail("unavailable", checked.error.detail);
        if (checked.value.route.route_id !== routeId) {
          return fail("unavailable", `the service answered for ${checked.value.route.route_id}`);
        }
        // The contract's model rule, which the schema cannot state: the airports are exactly the
        // route's ends and hubs.
        const needed = [
          ...new Set([...routeId.split("-"), ...checked.value.route.itineraries.map((i) => i.hub)]),
        ].sort();
        const given = checked.value.airports.map((a) => a.code);
        if (needed.join() !== given.join()) {
          return fail(
            "unavailable",
            `airports ${given.join()} are not the route's ${needed.join()}`,
          );
        }
        const version = await expected();
        if (!version.ok) return version;
        if (!sameVersion(version.value, checked.value.data_version)) {
          return {
            ok: false,
            error: {
              kind: "version_mismatch",
              file,
              detail: "the data service has another data version than the page",
            },
          };
        }
        return {
          ok: true,
          value: { route: checked.value.route, airports: checked.value.airports },
        };
      }
    }
  };
}
