// The browse list for one pair (specs/007-route-search FR-002, FR-003, research R1): built from
// the route document the explorer also shows. Pure.
import type { RouteFile, ShowcaseItinerary } from "@contract";

export type TimeOfDay = "morning" | "afternoon" | "evening";

export interface BrowseFilters {
  airlines: readonly string[];
  hubs: readonly string[];
  times: readonly TimeOfDay[];
  /** A share from 0 to 1, or null for no minimum. */
  minRate: number | null;
  /** ISO date, or null. Inside the period it keeps itineraries with a counted day then
   * (scheduled to connect, however it went). */
  date: string | null;
}

export const NO_FILTERS: BrowseFilters = {
  airlines: [],
  hubs: [],
  times: [],
  minRate: null,
  date: null,
};

export interface BrowseResult {
  rows: ShowcaseItinerary[];
  /** The pair's itineraries the filters hide. */
  hidden: number;
  /** Of those, the ones hidden only because a minimum rate excludes insufficient data. */
  hiddenInsufficient: number;
  /** Every airline and hub on the pair, for the filter choices. */
  airlines: string[];
  hubs: string[];
}

/** Morning before 12:00, afternoon 12:00–17:59, evening 18:00 or later, local time (FR-003). */
export function timeOfDay(localMinute: number): TimeOfDay {
  if (localMinute < 12 * 60) return "morning";
  if (localMinute < 18 * 60) return "afternoon";
  return "evening";
}

/** Rate descending, then paired days descending, insufficient data last, then id (FR-002). */
export function byFeasibility(a: ShowcaseItinerary, b: ShowcaseItinerary): number {
  const ra = a.result.rate;
  const rb = b.result.rate;
  if ((ra === null) !== (rb === null)) return ra === null ? 1 : -1;
  if (ra !== null && rb !== null && ra !== rb) return rb - ra;
  if (a.result.paired_days !== b.result.paired_days) {
    return b.result.paired_days - a.result.paired_days;
  }
  return a.itinerary_id < b.itinerary_id ? -1 : a.itinerary_id > b.itinerary_id ? 1 : 0;
}

function dayOffset(date: string, periodStart: string): number {
  return Math.round(
    (Date.parse(`${date}T00:00:00Z`) - Date.parse(`${periodStart}T00:00:00Z`)) / 86_400_000,
  );
}

export function browseRows(route: RouteFile, filters: BrowseFilters): BrowseResult {
  const all = [...route.itineraries].sort(byFeasibility);
  const { start, end } = route.period;
  const inPeriod = filters.date !== null && filters.date >= start && filters.date <= end;
  const day = inPeriod && filters.date !== null ? dayOffset(filters.date, start) : null;
  let hiddenInsufficient = 0;
  const rows = all.filter((it) => {
    const others =
      (filters.airlines.length === 0 ||
        filters.airlines.includes(it.airline) ||
        filters.airlines.includes(it.airline_out)) &&
      (filters.hubs.length === 0 || filters.hubs.includes(it.hub)) &&
      (filters.times.length === 0 ||
        filters.times.includes(timeOfDay(it.schedule.dep_local_min))) &&
      (day === null || it.daily.day_offset.includes(day));
    if (!others) return false;
    if (filters.minRate === null) return true;
    if (it.result.rate === null) {
      hiddenInsufficient += 1;
      return false;
    }
    return it.result.rate >= filters.minRate;
  });
  return {
    rows,
    hidden: all.length - rows.length,
    hiddenInsufficient,
    airlines: [...new Set(all.flatMap((i) => [i.airline, i.airline_out]))].sort(),
    hubs: [...new Set(all.map((i) => i.hub))].sort(),
  };
}
