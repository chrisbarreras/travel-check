// How screens reach the data: one source, provided once in main.tsx (contracts/data-access.md,
// Hooks). Components never load data themselves.
import type { ShowcaseIndex } from "@contract";
import { createContext, use, useCallback, useEffect, useState, type ReactNode } from "react";
import { buildLandingView, isTimestamp } from "./landing";
import { buildRouteView } from "./route";
import type { DataError, DataSource, LandingView, Result, RouteView } from "./types";

const DataSourceContext = createContext<DataSource | null>(null);

export function DataSourceProvider({
  source,
  children,
}: {
  source: DataSource;
  children: ReactNode;
}) {
  return <DataSourceContext value={source}>{children}</DataSourceContext>;
}

export type Loaded<T> = { state: "loading" } | { state: "ready"; view: T } | { state: "error" };

/** The provided data source (search uses it directly; specs/007-route-search). */
export function useDataSource(): DataSource {
  return useSource();
}

function useSource(): DataSource {
  const source = use(DataSourceContext);
  if (!source) throw new Error("data hooks need a DataSourceProvider");
  return source;
}

function report(error: DataError): Loaded<never> {
  console.error("Travel Check: showcase data could not be loaded", error);
  return { state: "error" };
}

/** Runs `load` for the current key; ignores answers for a key that is no longer current. */
function useLoaded<T>(key: string, load: () => Promise<Result<T>>): Loaded<T> {
  const [state, setState] = useState<{ key: string; loaded: Loaded<T> }>({
    key,
    loaded: { state: "loading" },
  });
  useEffect(() => {
    let current = true;
    void load().then((result) => {
      if (current) {
        setState({
          key,
          loaded: result.ok ? { state: "ready", view: result.value } : report(result.error),
        });
      }
    });
    return () => {
      current = false;
    };
    // `load` is recreated on each render; the key identifies what it loads.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return state.key === key ? state.loaded : { state: "loading" };
}

export type LandingState = Loaded<LandingView>;

export function useLandingView(): LandingState {
  const source = useSource();
  return useLoaded("landing", async () => {
    const [index, landing, manifest] = await Promise.all([
      source.getIndex(),
      source.getLanding(),
      source.getManifest(),
    ]);
    if (!index.ok) return index;
    if (!landing.ok) return landing;
    if (!manifest.ok) return manifest;
    return buildLandingView(index.value, landing.value, manifest.value);
  });
}

export interface ShowcaseView {
  index: ShowcaseIndex;
  builtAt: string;
}

/** The index and the build date, for the route picker and footer. */
export function useShowcase(): Loaded<ShowcaseView> {
  const source = useSource();
  return useLoaded("showcase", async (): Promise<Result<ShowcaseView>> => {
    const [index, manifest] = await Promise.all([source.getIndex(), source.getManifest()]);
    if (!index.ok) return index;
    if (!manifest.ok) return manifest;
    const builtAt = manifest.value.run.run_at;
    if (typeof builtAt !== "string" || !isTimestamp(builtAt)) {
      return {
        ok: false,
        error: { kind: "invalid", file: "manifest.json", detail: "run.run_at is not a timestamp" },
      };
    }
    return { ok: true, value: { index: index.value, builtAt } };
  });
}

/** Why a route has no view (specs/006 contracts/data-access.md). */
export type RouteMissing =
  | { state: "not_covered"; message: string | null }
  | { state: "reverse_covered"; reverseRouteId: string }
  | { state: "unavailable" }
  | { state: "offline" }
  | { state: "examples_only" };

/** A route's load: as `Loaded`, plus waking for a sleeping data service and the reasons a
 * route has no data. `retry` loads it again (the "Retry" button). */
export type RouteState = (Loaded<RouteView> | { state: "waking" } | RouteMissing) & {
  retry: () => void;
  /** A showcase route shown from its file while the data service may still add the
   * itineraries the file leaves out: an itinerary missing from the list may yet arrive. */
  fuller: boolean;
  /** A showcase route shown without a connection: its file can leave itineraries out, and
   * the rest could not be asked for (specs/009 FR-002). */
  partial: boolean;
};

function missing(error: DataError): Loaded<never> | RouteMissing {
  switch (error.kind) {
    case "not_covered":
      return { state: "not_covered", message: error.message ?? null };
    case "reverse_covered":
      return error.reverseRouteId
        ? { state: "reverse_covered", reverseRouteId: error.reverseRouteId }
        : { state: "not_covered", message: null };
    case "no_service":
      return { state: "examples_only" };
    case "offline":
      return { state: "offline" };
    case "unavailable":
    case "version_mismatch":
      console.error("Travel Check: route data is unavailable", error);
      return { state: "unavailable" };
    default:
      return report(error);
  }
}

/** One route's itineraries, loaded the first time the route is shown (FR-011). Routes
 * outside the showcase come from the data service, which may need to wake (FR-017). */
export function useRouteView(routeId: string): RouteState {
  const source = useSource();
  const [attempt, setAttempt] = useState(0);
  const key = `route:${routeId}:${String(attempt)}`;
  const [state, setState] = useState<{
    key: string;
    value: Loaded<RouteView> | { state: "waking" } | RouteMissing;
    fuller?: boolean;
    partial?: boolean;
  }>({ key, value: { state: "loading" } });
  useEffect(() => {
    // An object, so the async steps below read the latest value after awaiting.
    const live = { current: true };
    // Read through a function: after an await the effect may have been cleaned up.
    const alive = () => live.current;
    const onWaking = () => {
      if (alive()) setState({ key, value: { state: "waking" } });
    };
    void (async () => {
      const [index, route] = await Promise.all([
        source.getIndex(),
        source.getRoute(routeId, onWaking),
      ]);
      if (!alive()) return;
      if (!index.ok) {
        setState({ key, value: report(index.error) });
        return;
      }
      if (!route.ok) {
        setState({ key, value: missing(route.error) });
        return;
      }
      const view = buildRouteView(index.value, route.value.route, routeId, route.value.airports);
      // A showcase route is shown from its file at once; the data service then adds the
      // itineraries the file leaves out. Every value shown stays the same (specs/006 FR-004,
      // US3 scenario 4); on any problem the file's list simply stays.
      const showcase = index.value.routes.some((r) => r.route_id === routeId);
      const mayGrow = view.ok && showcase && source.getFullRoute !== undefined;
      setState({
        key,
        value: view.ok ? { state: "ready", view: view.value } : report(view.error),
        fuller: mayGrow,
      });
      if (!mayGrow || !source.getFullRoute) return;
      const settled = (value: Loaded<RouteView>, partial = false) => {
        if (alive()) setState({ key, value, fuller: false, partial });
      };
      const full = await source.getFullRoute(routeId);
      if (!full?.ok) {
        settled({ state: "ready", view: view.value }, full?.error.kind === "offline");
        return;
      }
      const shown = new Set(route.value.route.itineraries.map((i) => i.itinerary_id));
      const fuller = full.value.route.itineraries;
      const sameComparisons =
        JSON.stringify(full.value.route.comparisons) ===
        JSON.stringify(route.value.route.comparisons);
      const notesKept = route.value.route.disruption_notes.every((n) =>
        full.value.route.disruption_notes.some((f) => JSON.stringify(f) === JSON.stringify(n)),
      );
      if (
        !sameComparisons ||
        !notesKept ||
        fuller.length <= shown.size ||
        !route.value.route.itineraries.every((i) =>
          fuller.some(
            (f) => f.itinerary_id === i.itinerary_id && JSON.stringify(f) === JSON.stringify(i),
          ),
        )
      ) {
        settled({ state: "ready", view: view.value });
        return;
      }
      const wider = buildRouteView(index.value, full.value.route, routeId, full.value.airports);
      settled({ state: "ready", view: wider.ok ? wider.value : view.value });
    })();
    return () => {
      live.current = false;
    };
  }, [key, routeId, source]);
  const retry = useCallback(() => {
    setAttempt((n) => n + 1);
  }, []);
  const current = state.key === key;
  const value = current ? state.value : { state: "loading" as const };
  return {
    ...value,
    retry,
    fuller: current && state.fuller === true,
    partial: current && state.partial === true,
  };
}
