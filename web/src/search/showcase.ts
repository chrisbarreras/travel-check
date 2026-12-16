// Flight-number search over the 12 example routes, from the static files, for when the data
// service is asleep or unreachable (specs/007-route-search FR-014, SC-007, research R10).
// The files carry each slot's usual numbers (`find.legs`), not daily records, so a date is not
// matched against a day here.
import type { RouteFile, ShowcaseItinerary } from "@contract";
import { byFeasibility } from "./browse";
import { type Flight, flightCode } from "./parse";

export interface ShowcaseMatch {
  routeId: string;
  itinerary: ShowcaseItinerary;
}

export interface ShowcaseLookup {
  matches: ShowcaseMatch[];
  swapped: boolean;
}

const legCode = (it: ShowcaseItinerary, k: number): string | undefined =>
  it.find.legs[k]?.flight_number;

function pairs(routes: readonly RouteFile[], first: string, second: string | null) {
  return routes.flatMap((r) =>
    r.itineraries
      .filter((it) =>
        second === null
          ? legCode(it, 0) === first || legCode(it, 1) === first
          : legCode(it, 0) === first && legCode(it, 1) === second,
      )
      .map((itinerary) => ({ routeId: r.route_id, itinerary })),
  );
}

const ordered = (ms: ShowcaseMatch[]) =>
  [...ms].sort((a, b) => byFeasibility(a.itinerary, b.itinerary));

export function showcaseLookup(
  routes: readonly RouteFile[],
  flights: readonly Flight[],
): ShowcaseLookup {
  const [a, b] = flights.map(flightCode);
  if (a === undefined) return { matches: [], swapped: false };
  if (b === undefined) return { matches: ordered(pairs(routes, a, null)), swapped: false };
  const straight = pairs(routes, a, b);
  if (straight.length > 0) return { matches: ordered(straight), swapped: false };
  const reversed = pairs(routes, b, a);
  return { matches: ordered(reversed), swapped: reversed.length > 0 };
}
