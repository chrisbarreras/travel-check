// Loading search data with the free tier's waking states (specs/007-route-search FR-014).
import type { AirportList, Lookup, RouteFile, ShowcaseIndex, TwoStopLookup } from "@contract";
import { useCallback, useEffect, useRef, useState } from "react";
import { type DataError, useDataSource } from "../data";
import type { AirportOption } from "./airports";
import { type Flight, flightCode, MAX_FLIGHTS } from "./parse";
import { type ShowcaseLookup, showcaseLookup } from "./showcase";

export interface SearchAirport extends AirportOption {
  /** Arrivals with a covered one-stop itinerary. */
  destinations: readonly string[];
  /** Arrivals with a covered trip with two stops (specs/010). */
  twoStop: readonly string[];
}

/** Why only the examples can be searched. `offline`: the device has no connection (specs/009). */
export type Missing = "no_service" | "unavailable" | "offline";

/** Where search data came from: the data service, or the example routes only. */
export type SearchLoad<T> =
  | { state: "idle" }
  | { state: "loading" }
  | { state: "waking" }
  | { state: "ready"; value: T; examples: false }
  | { state: "examples"; value: T; reason: Missing; examples: true };

export const missingReason = (error: DataError): Missing =>
  error.kind === "offline" ? "offline" : "unavailable";

/** The example routes as an airport list, from the static index. */
export function exampleAirports(index: ShowcaseIndex): SearchAirport[] {
  const dests = new Map<string, string[]>();
  for (const r of index.routes) {
    dests.set(r.origin, [...(dests.get(r.origin) ?? []), r.dest]);
    if (!dests.has(r.dest)) dests.set(r.dest, []);
  }
  return index.airports
    .filter((a) => dests.has(a.code))
    .map((a) => ({
      code: a.code,
      name: a.name,
      city: a.city,
      destinations: [...(dests.get(a.code) ?? [])].sort(),
      twoStop: [],
    }));
}

/** The airports of both lists: those with one stop, and those only two-stop trips serve. */
export function mergeAirports(
  oneStop: AirportList["airports"],
  twoStop: AirportList["airports"],
): SearchAirport[] {
  const two = new Map(twoStop.map((a) => [a.code, a]));
  const known = new Set(oneStop.map((a) => a.code));
  return [
    ...oneStop.map((a) => ({ ...a, twoStop: two.get(a.code)?.destinations ?? [] })),
    ...twoStop
      .filter((a) => !known.has(a.code))
      .map((a) => ({ ...a, destinations: [], twoStop: a.destinations })),
  ];
}

/** The covered airports, loaded on first use (`load`), with the examples as the fallback. */
export function useSearchAirports(index: ShowcaseIndex): {
  airports: SearchLoad<SearchAirport[]>;
  /** The one-stop airports are there, but those of two-stop trips could not be loaded. */
  twoStopMissing: boolean;
  load: () => void;
  /** Loads the list again after it was unavailable (FR-014). */
  retry: () => void;
} {
  const source = useDataSource();
  const [state, setState] = useState<SearchLoad<SearchAirport[]>>({ state: "idle" });
  const [twoStopMissing, setTwoStopMissing] = useState(false);
  const started = useRef(false);
  const mounted = useRef(true);
  useEffect(
    () => () => {
      mounted.current = false;
    },
    [],
  );
  const load = useCallback(() => {
    if (started.current) return;
    started.current = true;
    const examples = (reason: Missing) => {
      if (mounted.current) {
        setState({ state: "examples", value: exampleAirports(index), reason, examples: true });
      }
    };
    if (!source.search) {
      examples("no_service");
      return;
    }
    setState({ state: "loading" });
    const search = source.search;
    void search
      .airports(() => {
        if (mounted.current) setState({ state: "waking" });
      })
      .then(async (result) => {
        // The service is awake now. Without the second list, one-stop browsing still works.
        const two = result.ok ? await search.twoStopAirports?.() : undefined;
        if (two && !two.ok) {
          console.error("Travel Check: two-stop airports could not be loaded", two.error);
        }
        if (!mounted.current) return;
        if (result.ok) {
          setTwoStopMissing(two?.ok === false);
          setState({
            state: "ready",
            value: mergeAirports(result.value.airports, two?.ok ? two.value.airports : []),
            examples: false,
          });
        } else {
          console.error("Travel Check: airports could not be loaded", result.error);
          started.current = false; // Retry may try again
          examples(missingReason(result.error));
        }
      });
  }, [index, source.search]);
  const retry = useCallback(() => {
    started.current = false;
    load();
  }, [load]);
  return { airports: state, twoStopMissing, load, retry };
}

export type LookupLoad =
  | { state: "idle" }
  | { state: "loading" }
  | { state: "waking" }
  | { state: "ready"; key: string; value: Lookup }
  /** Three flights (specs/010). The examples have no such trips, so there is no fallback. */
  | { state: "trip"; key: string; value: TwoStopLookup }
  | { state: "trip_missing"; key: string; reason: Missing }
  | {
      state: "examples";
      key: string;
      value: ShowcaseLookup;
      /** False when an example route could not be loaded: then a missing match proves nothing. */
      complete: boolean;
      reason: Missing;
    };

/** Runs lookups; without the service, over the example routes' static files. */
export function useLookup(index: ShowcaseIndex): {
  lookup: LookupLoad;
  run: (flights: readonly Flight[], date: string | null) => void;
  /** Runs the last lookup again (the "Retry" of FR-014). */
  retry: () => void;
  reset: () => void;
} {
  const source = useDataSource();
  const [state, setState] = useState<LookupLoad>({ state: "idle" });
  const generation = useRef(0);
  const last = useRef<{ flights: readonly Flight[]; date: string | null } | null>(null);
  useEffect(
    () => () => {
      generation.current += 1;
    },
    [],
  );

  const examples = useCallback(
    async (flights: readonly Flight[]) => {
      const files = await Promise.all(index.routes.map((r) => source.getRoute(r.route_id)));
      const routes: RouteFile[] = files.flatMap((f) => (f.ok ? [f.value.route] : []));
      return { value: showcaseLookup(routes, flights), complete: routes.length === files.length };
    },
    [index, source],
  );

  const run = useCallback(
    (flights: readonly Flight[], date: string | null) => {
      generation.current += 1;
      last.current = { flights, date };
      const mine = generation.current;
      const current = () => generation.current === mine;
      const key = `${flights.map(flightCode).join(",")}@${date ?? ""}`;
      const fallback = (reason: Missing) => {
        void examples(flights).then((found) => {
          if (current()) setState({ state: "examples", key, ...found, reason });
        });
      };
      const waking = () => {
        if (current()) setState({ state: "waking" });
      };
      if (flights.length === MAX_FLIGHTS) {
        if (!source.search?.twoStopLookup) {
          setState({ state: "trip_missing", key, reason: "no_service" });
          return;
        }
        setState({ state: "loading" });
        void source.search.twoStopLookup(flights.map(flightCode), date, waking).then((result) => {
          if (!current()) return;
          if (result.ok) setState({ state: "trip", key, value: result.value });
          else {
            console.error("Travel Check: lookup failed", result.error);
            setState({ state: "trip_missing", key, reason: missingReason(result.error) });
          }
        });
        return;
      }
      if (!source.search) {
        fallback("no_service");
        return;
      }
      setState({ state: "loading" });
      void source.search.lookup(flights.map(flightCode), date, waking).then((result) => {
        if (!current()) return;
        if (result.ok) setState({ state: "ready", key, value: result.value });
        else {
          console.error("Travel Check: lookup failed", result.error);
          fallback(missingReason(result.error));
        }
      });
    },
    [examples, source.search],
  );

  const retry = useCallback(() => {
    if (last.current) run(last.current.flights, last.current.date);
  }, [run]);

  const reset = useCallback(() => {
    generation.current += 1;
    setState({ state: "idle" });
  }, []);

  return { lookup: state, run, retry, reset };
}
