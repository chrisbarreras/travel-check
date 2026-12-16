// What is known when an itinerary is not covered (specs/008-coverage-fallbacks): each flight's
// own record, why two flights are not covered, and similar connections at the hub. Every
// figure is labelled for what it is, with its sample and period (constitution I).
import type { FlightRecord, FlightRecords, HubPool, UncoveredPair } from "@contract";
import { localTime, percentOf } from "../format";
import { bandText, smallSampleText } from "./text";

const days = (n: number) => `${String(n)} ${n === 1 ? "day" : "days"}`;
const leg = (r: FlightRecord) =>
  `${r.origin} ${localTime(r.dep_local_min).text} → ${r.dest} ${localTime(r.arr_local_min).text}`;

function recordText(r: FlightRecord, period: string): string {
  const counted = r.scheduled_days - r.excluded;
  if (r.status === "ok") {
    return `arrived on time (within 15 minutes) on ${String(percentOf(r.on_time, counted))}% of ${days(counted)}, ${period}`;
  }
  return `insufficient data for a rate (${days(counted)}, ${period})`;
}

/** One flight's own record on each leg (US2): this flight, not the connection. */
export function FlightRecordView({ records, period }: { records: FlightRecords; period: string }) {
  const code = `${records.flight.airline} ${String(records.flight.number)}`;
  if (records.legs.length === 0) return null;
  return (
    <section className="flight-record" aria-label={`${code}: its own record`}>
      <h4>{code}: this flight’s own record, not the connection</h4>
      <ul>
        {records.legs.map((r) => (
          <li key={`${r.origin}-${r.dest}`}>
            <span>{leg(r)}</span>
            <span>{recordText(r, period)}</span>
            {r.small_sample ? (
              <span>{smallSampleText("Arrived on time", r.small_sample)}.</span>
            ) : null}
            {r.cancelled > 0 || r.diverted > 0 ? (
              <span>
                Cancelled on {days(r.cancelled)}, diverted on {days(r.diverted)}.
              </span>
            ) : null}
            {r.excluded > 0 ? (
              <span>{days(r.excluded)} not counted: no arrival time was reported.</span>
            ) : null}
          </li>
        ))}
      </ul>
      {records.total_legs > records.legs.length ? (
        <p className="muted">
          Showing {records.legs.length} of the {records.total_legs} legs flown under this number.
        </p>
      ) : null}
    </section>
  );
}

/** Similar covered connections at the hub (D20): not specific to these flights. */
export function HubPoolView({ pool, period }: { pool: HubPool; period: string }) {
  const when = `${pool.time_of_day} arrivals with a layover of ${bandText(pool.band)}`;
  if (pool.status !== "ok" || pool.rate === null) {
    return (
      <p className="hub-pool">
        Similar connections at {pool.hub} ({when}): too few similar connections or days to give a
        figure.
      </p>
    );
  }
  return (
    <p className="hub-pool">
      Similar connections at {pool.hub}, not these flights: covered one-stop itineraries with {when}{" "}
      worked on {percentOf(pool.count_feasible, pool.paired_days)}% of {days(pool.paired_days)},
      pooled over {pool.itineraries} itineraries, {period}.
    </p>
  );
}

const REASONS: Readonly<Record<UncoveredPair["reason"], (nc: UncoveredPair) => string>> = {
  no_meeting_airport: (nc) =>
    `These flights do not meet: ${nc.first.flight_number} usually arrives at ${nc.first.dest}, and ${nc.second.flight_number} usually leaves from ${nc.second.origin}.`,
  returns_to_origin: (nc) =>
    `${nc.second.flight_number} usually returns from ${nc.hub ?? ""} to ${nc.first.origin}, where ${nc.first.flight_number} started: that is a round trip, not a one-stop itinerary.`,
  airlines_not_paired: (nc) =>
    `These flights meet at ${nc.hub ?? ""}, but they are sold by different airlines that are not analyzed as partners (${nc.first.flight_number.slice(0, 2)} and ${nc.second.flight_number.slice(0, 2)}), so connections between them are not covered.`,
  hub_not_analyzed: (nc) =>
    `These flights meet at ${nc.hub ?? ""}, but connections there are not analyzed. The analyzed hubs are ${nc.analyzed_hubs.join(", ")}.`,
  layover_outside_limits: (nc) =>
    `These flights meet at ${nc.hub ?? ""} with a usual layover of ${String(nc.layover_min ?? 0)} minutes, outside the analyzed limits of ${String(nc.min_connection_min)} minutes to ${String(nc.max_layover_min / 60)} hours.`,
  not_sold_or_rare: (nc) =>
    `These flights meet at ${nc.hub ?? ""} with a usual layover of ${String(nc.layover_min ?? 0)} minutes, but they are not a covered itinerary: the connection is not sold as one ticket often enough in the ticket sample, or did not connect on enough days.`,
};

/** Why two flights in the data form no covered itinerary (D22), with what is known. */
export function UncoveredPairView({ nc, period }: { nc: UncoveredPair; period: string }) {
  return (
    <div className="not-covered">
      <p role="alert">{REASONS[nc.reason](nc)}</p>
      {nc.hub_pool ? <HubPoolView pool={nc.hub_pool} period={period} /> : null}
    </div>
  );
}
