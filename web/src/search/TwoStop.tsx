// Trips with two stops (specs/010-multi-stop contracts/ui.md): a trip's card, the list for two
// airports, and the result for three flight numbers. Every rate is the whole trip's, from its
// own days; the rates of two connections are never combined (FR-004).
import type {
  TwoStopLookup,
  TwoStopMatch,
  TwoStopMonth,
  TwoStopRoute,
  TwoStopTrip,
} from "@contract";
import { type ReactNode, useCallback, useEffect, useState } from "react";
import { Definition } from "../components/Definition";
import { useDataSource } from "../data";
import { dayOffsetText, duration, localTime, percentOf, periodText } from "../format";
import { airlineName } from "../format/airlines";
import { FlightRecordsView } from "./fallbacks";
import type { Flight } from "./parse";
import { dayText, historyText, monthName, notInData, shareText, TWO_STOP_ANCHOR } from "./text";
import { type Missing, missingReason } from "./useSearch";

const days = (n: number) => `${String(n)} ${n === 1 ? "day" : "days"}`;
const moreDays = (n: number) => `${String(n)} more ${n === 1 ? "day" : "days"}`;
const spaced = (f: Flight) => `${f.airline} ${String(f.number)}`;

function tripTitle(t: TwoStopTrip): string {
  const airlines = [...new Set(t.legs.map((l) => airlineName(l.airline)))].join(" and ");
  const [first, second] = t.connections;
  return `${t.route_id.replace("-", " to ")}: ${airlines} via ${first.airport} and ${second.airport}`;
}

function tripRate(t: TwoStopTrip, period: string): string {
  return t.rate === null
    ? `insufficient data (${days(t.paired_days)}, ${period})`
    : `the whole trip worked on ${String(percentOf(t.count_worked, t.paired_days))}% of ${days(t.paired_days)}, ${period}`;
}

/** Whether the flights were scheduled to connect on the asked day, and under these numbers. The
 * service does not say how the day went, and neither may this text (constitution I). */
function onDate(date: string, m: TwoStopMatch): string {
  const day = dayText(date);
  const connected = {
    connected: `The flights were scheduled to connect on ${day}. Whether they did that day is not shown here`,
    not_counted: `The flights were scheduled to connect on ${day}, but that day is not counted: a flight’s actual times are missing`,
    outside_data: `Not known for ${day}: part of the trip is outside the data period`,
    not_connected: `The flights were not scheduled to connect on ${day}`,
  }[m.on_date ?? "not_connected"];
  return m.numbers_on_date
    ? `${connected}.`
    : `${connected}. The numbers asked for were not on all of these flights that day.`;
}

// Either the flights were not scheduled to connect that month, or their actual times are missing.
const NO_DAYS = "no days counted";

/** A month's rate, or null below the minimum sample of the month or of the whole trip. */
const monthRate = (t: TwoStopTrip, m: TwoStopMonth): number | null =>
  t.rate === null ? null : m.rate;

function history(key: string, t: TwoStopTrip): string {
  const month = t.months.find((m) => m.month === key);
  if (!month || month.paired_days === 0) return `History for ${monthName(key)}: ${NO_DAYS}.`;
  const rate = monthRate(t, month);
  return historyText(key, {
    month: month.month,
    status: rate === null ? "insufficient_data" : "ok",
    rate,
    paired_days: month.paired_days,
    note_ids: [],
  });
}

/** Where the trip's failed days were lost, and each month. Below the minimum sample only the
 * number of days is shown, without any outcome (constitution I). */
function TripDetails({ trip: t, cutoff }: { trip: TwoStopTrip; cutoff: number }) {
  const [first, second] = t.connections;
  const n = t.paired_days;
  const alone = (count: number) =>
    ` This connection alone worked on ${String(percentOf(count, n))}%.`;
  const disrupted = [
    ...(t.cancelled_days > 0 ? [`${days(t.cancelled_days)} with a cancelled flight`] : []),
    ...(t.diverted_days > 0 ? [`${days(t.diverted_days)} with a diverted flight`] : []),
  ];
  const needed = (c: TwoStopTrip["connections"][number]) =>
    `${duration(c.layover_min)} on schedule, ${duration(c.min_connection_min + cutoff)} needed`;
  return (
    <details className="trip-details">
      <summary>
        Connections and months<span className="visually-hidden"> of {tripTitle(t)}</span>
      </summary>
      {t.rate === null ? null : (
        <>
          <p>Of the {days(n)} on which the three flights were scheduled to connect:</p>
          <ul>
            <li>
              the connection at {first.airport} ({needed(first)}) failed on{" "}
              {days(first.failed_here)}.{alone(first.count_feasible)}
            </li>
            <li>
              the connection at {second.airport} ({needed(second)}) failed on{" "}
              {moreDays(second.failed_here)}, when the one at {first.airport} had worked.
              {alone(second.count_feasible)}
            </li>
          </ul>
          {disrupted.length > 0 ? <p>These include {disrupted.join(" and ")}.</p> : null}
        </>
      )}
      {t.excluded_quality > 0 ? (
        <p>{moreDays(t.excluded_quality)} not counted: a flight’s actual times are missing.</p>
      ) : null}
      <table>
        <caption>The whole trip, by month</caption>
        <thead>
          <tr>
            <th scope="col">Month</th>
            <th scope="col">Worked</th>
            <th scope="col">Days</th>
          </tr>
        </thead>
        <tbody>
          {t.months.map((m) => (
            <tr key={m.month}>
              <th scope="row">{monthName(m.month)}</th>
              <td>
                {m.paired_days === 0
                  ? NO_DAYS
                  : monthRate(t, m) === null
                    ? "insufficient data"
                    : `${String(percentOf(m.count_worked, m.paired_days))}%`}
              </td>
              <td>{m.paired_days}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

function TripCard({
  trip: t,
  period,
  cutoff,
  flights,
  children,
}: {
  trip: TwoStopTrip;
  period: string;
  /** Minutes before departure at which boarding closes. */
  cutoff: number;
  /** The flights' line, when it is not the usual numbers. */
  flights?: string;
  children?: ReactNode;
}) {
  const [first, , last] = t.legs;
  return (
    <li className="list-card trip-card" data-itinerary={t.itinerary_id}>
      <span className="list-card-title">{tripTitle(t)}</span>
      <span className={t.rate === null ? "list-card-rate insufficient" : "list-card-rate"}>
        {tripRate(t, period)}
      </span>
      {children}
      <span>
        {localTime(first.dep_local_min).text} to {localTime(last.arr_local_min).text}
        {dayOffsetText(t.arr_day_offset)}, local times · {duration(t.travel_min)} in all
      </span>
      <span>
        Layovers:{" "}
        {t.connections.map((c) => `${duration(c.layover_min)} at ${c.airport}`).join(", ")}
      </span>
      <span>{flights ?? `Usually ${t.legs.map((l) => l.flight_number).join(", ")}`}</span>
      <TripDetails trip={t} cutoff={cutoff} />
    </li>
  );
}

const Meaning = ({ text }: { text: string }) => (
  <Definition
    summary="What “the whole trip worked” means"
    definition={{
      key: "connection_feasibility",
      methodology_anchor: TWO_STOP_ANCHOR,
      text,
    }}
  />
);

type RouteLoad =
  | { state: "loading" }
  | { state: "waking" }
  | { state: "ready"; value: TwoStopRoute }
  | { state: "failed"; reason: Missing };

/** The covered two-stop trips between two airports (US2), after the one-stop list. */
export function TwoStopTrips({
  origin,
  dest,
  filtered,
}: {
  origin: string;
  dest: string;
  /** Whether a one-stop list with filters is shown above. */
  filtered: boolean;
}) {
  const source = useDataSource();
  const [load, setLoad] = useState<RouteLoad>({ state: "loading" });
  const [tries, setTries] = useState(0);
  useEffect(() => {
    let live = true;
    const waking = () => {
      if (live) setLoad({ state: "waking" });
    };
    void source.search?.twoStopRoute?.(origin, dest, waking).then((r) => {
      if (!live) return;
      if (r.ok) setLoad({ state: "ready", value: r.value });
      else {
        console.error("Travel Check: two-stop trips could not be loaded", r.error);
        setLoad({ state: "failed", reason: missingReason(r.error) });
      }
    });
    return () => {
      live = false;
    };
  }, [source.search, origin, dest, tries]);
  const retry = useCallback(() => {
    setLoad({ state: "loading" });
    setTries((n) => n + 1);
  }, []);

  if (load.state === "loading") return <p className="muted">Loading trips with two stops…</p>;
  if (load.state === "waking") {
    return (
      <p role="status" aria-live="polite">
        Trips with two stops: waking the data service, this can take up to a minute.
      </p>
    );
  }
  if (load.state === "failed") {
    return (
      <div role="alert" className="route-status">
        <p>
          {load.reason === "offline"
            ? "Trips with two stops need a connection."
            : "Trips with two stops could not be loaded."}
        </p>
        <button type="button" onClick={retry}>
          Retry
        </button>
      </div>
    );
  }
  const { trips, total, period, definition, parameters } = load.value;
  if (total === 0) return null;
  const when = periodText(period);
  const notes = [
    ...(trips.length < total
      ? [`Showing the ${String(trips.length)} most reliable.`]
      : total > 1
        ? ["The most reliable first."]
        : []),
    ...(filtered ? ["The choices above narrow the one-stop list only."] : []),
  ];
  return (
    <section className="browse-results" aria-labelledby="two-stop-heading">
      <h3 id="two-stop-heading">
        {origin} to {dest}: {total} covered {total === 1 ? "trip" : "trips"} with two stops
      </h3>
      {notes.length > 0 ? <p className="muted">{notes.join(" ")}</p> : null}
      <Meaning text={definition} />
      <ol className="browse-list">
        {trips.map((t) => (
          <TripCard
            key={t.itinerary_id}
            trip={t}
            period={when}
            cutoff={parameters.boarding_cutoff_min}
          />
        ))}
      </ol>
    </section>
  );
}

/** Each of the two connections as a lookup of its own (D41). The date is the first flight's, so
 * only the first connection keeps it: the second may leave the next day (D43). */
export function ConnectionOffers({
  flights,
  date,
  onPick,
}: {
  flights: readonly Flight[];
  date: string | null;
  onPick: (flights: Flight[], date: string | null) => void;
}) {
  const [a, b, c] = flights;
  if (!a || !b || !c) return null;
  return (
    <p>
      Look up one connection on its own:{" "}
      {[
        { pair: [a, b], on: date },
        { pair: [b, c], on: null },
      ].map(({ pair, on }, k) => (
        <button
          key={k} // the same number can fly twice, so the numbers are no key
          type="button"
          className="link-button"
          onClick={() => {
            onPick(pair, on);
          }}
        >
          {pair.map(spaced).join(" and ")}
          {date && !on ? " (any date)" : ""}
        </button>
      ))}
    </p>
  );
}

/** The answer for three flight numbers (US1). */
export function TwoStopResult({
  lookup,
  onPick,
}: {
  lookup: TwoStopLookup;
  onPick: (flights: Flight[], date: string | null) => void;
}) {
  const period = periodText(lookup.period);
  const records = <FlightRecordsView records={lookup.records} period={period} />;
  const offers = <ConnectionOffers flights={lookup.flights} date={lookup.date} onPick={onPick} />;
  if (lookup.outcome === "number_not_in_data") {
    return (
      <>
        <div className="lookup-message" role="alert">
          {lookup.flights
            .filter(
              (f, k, all) => !f.in_data && all.findIndex((g) => spaced(g) === spaced(f)) === k,
            )
            .map((f) => (
              <p key={spaced(f)}>
                {spaced(f)} {notInData(period)}
              </p>
            ))}
        </div>
        {offers}
        {records}
      </>
    );
  }
  if (lookup.outcome === "no_covered_trip") {
    return (
      <div className="lookup-message">
        <p role="alert">
          All three flights are in the data, but together they are not a covered trip with two
          stops. That happens when the trip is not sold as one ticket often enough in the ticket
          sample, when a layover is outside the limits, or when the flights connected on too few
          days.
        </p>
        <p>
          How often each connection works does not tell how often the whole trip does: the same
          delay can break both.
        </p>
        {offers}
        {records}
      </div>
    );
  }
  const asked = lookup.travel_order ?? lookup.flights.map((f) => `${f.airline}${String(f.number)}`);
  return (
    <div className="lookup-message">
      {lookup.travel_order ? (
        <p>These flights are flown in another order: {lookup.travel_order.join(", ")}.</p>
      ) : null}
      {lookup.outcome === "not_on_date" && lookup.date ? (
        <p role="alert">
          These flights were not scheduled to connect as a trip on {dayText(lookup.date)}. The
          result over the whole period:
        </p>
      ) : null}
      {lookup.total_matches > lookup.matches.length ? (
        <p>
          {lookup.total_matches} trips use these numbers. Showing the {lookup.matches.length} most
          reliable.
        </p>
      ) : null}
      <ol className="browse-list">
        {lookup.matches.map((m) => (
          <TripCard
            key={m.trip.itinerary_id}
            trip={m.trip}
            period={period}
            cutoff={lookup.parameters.boarding_cutoff_min}
            flights={asked
              .map(
                (code, k) =>
                  `${code} (this number on ${shareText(m.number_shares[k] ?? 0)} of the flight’s days)`,
              )
              .join("; ")}
          >
            {lookup.history_month ? <span>{history(lookup.history_month, m.trip)}</span> : null}
            {lookup.date && m.on_date !== null ? <span>{onDate(lookup.date, m)}</span> : null}
          </TripCard>
        ))}
      </ol>
      <Meaning text={lookup.definition} />
      {records}
    </div>
  );
}
