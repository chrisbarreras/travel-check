// What is known when an itinerary is not covered (specs/008-coverage-fallbacks): each flight's
// own record, why two flights are not covered, and similar connections at the hub. Every
// figure is labelled for what it is, with its sample and period (constitution I).
import type { FlightRecord, FlightRecords, HubPool, UncoveredPair } from "@contract";
import { Definition } from "../components/Definition";
import { duration, localTime, percentOf } from "../format";
import { bandText, count, ON_TIME, ON_TIME_ANCHOR, smallSampleText } from "./text";

const days = (n: number) => `${String(n)} ${n === 1 ? "day" : "days"}`;
const leg = (r: FlightRecord) =>
  `${r.origin} ${localTime(r.dep_local_min).text} → ${r.dest} ${localTime(r.arr_local_min).text}`;

function recordText(r: FlightRecord, period: string): string {
  const counted = r.scheduled_days - r.excluded;
  if (r.status === "ok") {
    return `arrived on time on ${String(percentOf(r.on_time, counted))}% of ${days(counted)}, ${period}`;
  }
  return `insufficient data for a rate (${days(counted)}, ${period})`;
}

/** One flight's own record on each leg (US2): this flight, not the connection. */
function FlightRecordView({
  code,
  legs,
  total,
  period,
}: {
  code: string;
  legs: readonly FlightRecord[];
  /** The legs flown under this number; `legs` can be fewer. */
  total: number;
  period: string;
}) {
  if (legs.length === 0) return null;
  return (
    <section className="flight-record" aria-label={`${code}: its own record`}>
      <h4>{code}: this flight’s own record, not the connection</h4>
      <ul>
        {legs.map((r) => (
          <li key={`${r.origin}-${r.dest}`}>
            <span>{leg(r)}</span>
            <span>{recordText(r, period)}</span>
            {r.small_sample ? (
              <span>{smallSampleText("Arrived on time", r.small_sample)}.</span>
            ) : null}
            {/* Below the small-sample floor, only the number of days (FR-008, D28). */}
            {(r.status === "ok" || r.small_sample) && (r.cancelled > 0 || r.diverted > 0) ? (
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
      {total > legs.length ? (
        <p className="muted">
          Showing {legs.length} of the {total} legs flown under this number.
        </p>
      ) : null}
    </section>
  );
}

/** Each asked flight's own record (specs/008 US2). */
export function FlightRecordsView({
  records,
  period,
}: {
  records: readonly FlightRecords[];
  period: string;
}) {
  if (!records.some((r) => r.legs.length > 0)) return null;
  // A number that flies twice in one trip has one record, with the legs of both.
  const byNumber = new Map<string, { legs: FlightRecord[]; total: number }>();
  for (const r of records) {
    const code = `${r.flight.airline} ${String(r.flight.number)}`;
    const legs = byNumber.get(code)?.legs ?? [];
    const more = r.legs.filter(
      (l) => !legs.some((x) => x.origin === l.origin && x.dest === l.dest),
    );
    byNumber.set(code, { legs: [...legs, ...more], total: r.total_legs });
  }
  return (
    <div className="flight-records">
      <h3 className="results-heading">Each flight’s own record</h3>
      <Definition
        summary="What “on time” means"
        definition={{ key: "flight_on_time", methodology_anchor: ON_TIME_ANCHOR, text: ON_TIME }}
      />
      {[...byNumber].map(([code, { legs, total }]) => (
        <FlightRecordView key={code} code={code} legs={legs} total={total} period={period} />
      ))}
    </div>
  );
}

/** Similar covered connections at the hub (D20): not specific to these flights. The sample is
 * connections scheduled, over many itineraries, so it is not called days. */
export function HubPoolView({ pool, period }: { pool: HubPool; period: string }) {
  const similar = `reaching ${pool.hub} in the ${pool.time_of_day}, with a layover of ${bandText(pool.band)}`;
  if (pool.status !== "ok" || pool.rate === null) {
    return (
      <p className="hub-pool">
        Similar connections at {pool.hub} ({similar}): too few similar connections or days to give a
        figure.
      </p>
    );
  }
  return (
    <p className="hub-pool">
      Similar connections at {pool.hub}, not these flights: covered one-stop itineraries {similar},
      worked {percentOf(pool.count_feasible, pool.paired_days)}% of the time, over{" "}
      {count(pool.paired_days)} scheduled connections on {count(pool.itineraries)} itineraries,{" "}
      {period}.
    </p>
  );
}

const REASONS: Readonly<Record<UncoveredPair["reason"], (nc: UncoveredPair) => string>> = {
  no_meeting_airport: (nc) =>
    `These flights do not meet: ${nc.first.flight_number} usually arrives at ${nc.first.dest}, and ${nc.second.flight_number} usually leaves from ${nc.second.origin}.`,
  returns_to_origin: (nc) =>
    `${nc.second.flight_number} flies back from ${nc.hub ?? ""} to ${nc.first.origin}, where ${nc.first.flight_number} started: that is a round trip, not a one-stop itinerary.`,
  airlines_not_paired: (nc) =>
    `These flights meet at ${nc.hub ?? ""}, but they are sold by different airlines that are not analyzed as partners (${nc.first.flight_number.slice(0, 2)} and ${nc.second.flight_number.slice(0, 2)}), so connections between them are not covered.`,
  no_covered_connections_there: (nc) =>
    `These flights meet at ${nc.hub ?? ""}, but no one-stop itinerary that connects there is covered: none is both sold as one ticket often enough in the ticket sample and flown on enough days.`,
  leaves_before_arrival: (nc) =>
    `${nc.second.flight_number} leaves ${nc.hub ?? ""} at ${localTime(nc.second.dep_local_min).text}, ${duration(nc.leaves_early_min ?? 0)} before ${nc.first.flight_number} arrives at ${localTime(nc.first.arr_local_min).text} (usual times), so they do not connect.`,
  layover_outside_limits: (nc) =>
    `These flights meet at ${nc.hub ?? ""} with a usual layover of ${duration(nc.layover_min ?? 0)}, outside the analyzed limits of ${duration(nc.min_connection_min)} to ${duration(nc.max_layover_min)}.`,
  not_sold_or_rare: (nc) =>
    `These flights meet at ${nc.hub ?? ""} with a usual layover of ${duration(nc.layover_min ?? 0)}, but they are not a covered one-stop itinerary: that trip, from ${nc.first.origin} to ${nc.second.dest}, is not sold as one ticket often enough in the ticket sample, or the flights did not connect on enough days.`,
};

const legDays = (r: FlightRecord) =>
  `${r.flight_number} from ${r.origin} to ${r.dest} (scheduled on ${days(r.scheduled_days)})`;

/** Why two flights in the data form no covered itinerary (D22), with what is known. */
export function UncoveredPairView({ nc, period }: { nc: UncoveredPair; period: string }) {
  return (
    <div className="not-covered">
      <p role="alert">{REASONS[nc.reason](nc)}</p>
      {/* A number can fly many legs: say how often these were flown (review round 3). */}
      <p className="muted">
        Compared: {legDays(nc.first)} and {legDays(nc.second)}, {period}.
      </p>
      {nc.hub_pool ? <HubPoolView pool={nc.hub_pool} period={period} /> : null}
    </div>
  );
}
