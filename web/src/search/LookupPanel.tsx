// Find an itinerary from pasted flight numbers or a /check link (specs/007-route-search US2,
// US3, FR-006 to FR-011).
import type { Lookup, LookupMatch, ShowcaseIndex } from "@contract";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { duration, localTime, periodText, rateText } from "../format";
import { airlineName } from "../format/airlines";
import {
  type Flight,
  flightCode,
  checkLink,
  MAX_FLIGHTS,
  type TripQuery,
  parseTrip,
} from "./parse";
import { FlightRecordsView, UncoveredPairView } from "./fallbacks";
import {
  ACCEPTED_FORMS,
  dayText,
  historyText,
  notInData,
  shareText,
  smallSampleText,
  tripDayText,
} from "./text";
import { ConnectionOffers, TwoStopResult } from "./TwoStop";
import { type LookupLoad, useLookup } from "./useSearch";
import { Definition } from "../components/Definition";
import { itineraryName } from "../components/ItineraryCard";
import { timesText } from "../explorer/ItineraryList";

const spaced = (f: Flight) => `${f.airline} ${String(f.number)}`;

/** Where the page's /check address lives. */
export const checkPath = (): string => `${import.meta.env.BASE_URL}check/`;

export function LookupPanel({
  index,
  initial,
  pasted = null,
  onOpen,
}: {
  index: ShowcaseIndex;
  /** A lookup from the address (/check?flights=…), run once on load. */
  initial: TripQuery | null;
  /** Shared text (specs/009 US2): shown in the box and looked up as if pasted. */
  pasted?: string | null;
  onOpen: (routeId: string, itineraryId: string) => void;
}) {
  const id = useId();
  const { lookup, run, retry } = useLookup(index);
  const [text, setText] = useState(
    pasted ?? (initial ? initial.flights.map(spaced).join(", ") : ""),
  );
  const [query, setQuery] = useState<TripQuery | null>(initial);
  const ran = useRef(false);

  const start = (q: TripQuery, updateAddress: boolean) => {
    setQuery(q);
    if (q.flights.length === 0) return;
    run(q.flights, q.date);
    if (updateAddress) {
      window.history.replaceState(null, "", `${checkPath()}${checkLink(q)}`);
    }
  };

  useEffect(() => {
    if (ran.current || !initial) return;
    ran.current = true;
    if (initial.flights.length === 0) return;
    run(initial.flights, initial.date);
    // As after a paste, the address becomes the lookup's own link: it never holds the text.
    if (pasted !== null) {
      window.history.replaceState(null, "", `${checkPath()}${checkLink(initial)}`);
    }
  }, [initial, pasted, run]);

  const pick = (flights: Flight[], date: string | null) => {
    const q: TripQuery = { flights, date, extra: [], problems: [] };
    setText(flights.map(spaced).join(", "));
    start(q, true);
  };

  return (
    <div className="lookup">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          start(parseTrip(text), true);
        }}
      >
        <label htmlFor={`${id}-text`}>Flight numbers, or text copied from a booking</label>
        <textarea
          id={`${id}-text`}
          rows={3}
          value={text}
          placeholder="For example: DL 988, DL 1497 on Mar 18, 2026"
          onChange={(e) => {
            setText(e.target.value);
          }}
        />
        <p className="muted">
          The text stays in your browser: only the flight numbers and the date are looked up.
        </p>
        <button type="submit">Find</button>
      </form>
      <div role="status" aria-live="polite" className="lookup-result">
        {query ? <QueryEcho query={query} onPick={pick} /> : null}
        {query && query.flights.length > 0 ? (
          <LookupView
            index={index}
            query={query}
            lookup={lookup}
            onOpen={onOpen}
            onRetry={retry}
            onPick={pick}
          />
        ) : null}
      </div>
    </div>
  );
}

function QueryEcho({
  query,
  onPick,
}: {
  query: TripQuery;
  onPick: (flights: Flight[], date: string | null) => void;
}) {
  // Two or three more flights are offered together: usually the way back (D42).
  const { extra } = query;
  const groups = extra.length > MAX_FLIGHTS ? extra.map((f) => [f]) : [extra];
  if (query.flights.length === 0) {
    return (
      <div className="lookup-message">
        {query.problems.map((p) => (
          <p key={p}>{p}</p>
        ))}
        <p>No flight number found. {ACCEPTED_FORMS}</p>
      </div>
    );
  }
  return (
    <div className="lookup-echo">
      <p>
        Read: {query.flights.map(spaced).join(", ")}
        {query.date ? ` · ${dayText(query.date)}` : ""}
      </p>
      {query.problems.map((p) => (
        <p key={p} className="note">
          {p}
        </p>
      ))}
      {query.extra.length > 0 ? (
        <p>
          Used the first {query.flights.length === 2 ? "two" : "three"} flight numbers. Also found:{" "}
          {groups.map((g) => (
            <button
              key={g.map(flightCode).join()}
              type="button"
              className="link-button"
              onClick={() => {
                onPick(g, null); // the date read is the first flights' (D43)
              }}
            >
              {g.map(spaced).join(", ")}
              {query.date ? " (any date)" : ""}
            </button>
          ))}
        </p>
      ) : null}
    </div>
  );
}

function LookupView({
  index,
  query,
  lookup,
  onOpen,
  onRetry,
  onPick,
}: {
  index: ShowcaseIndex;
  query: TripQuery;
  lookup: LookupLoad;
  onOpen: (routeId: string, itineraryId: string) => void;
  onRetry: () => void;
  onPick: (flights: Flight[], date: string | null) => void;
}) {
  switch (lookup.state) {
    case "idle":
      return null;
    case "loading":
      return <p className="muted">Looking up…</p>;
    case "waking":
      return <p>Waking the data service, this can take up to a minute.</p>;
    case "examples":
      return (
        <ExampleResults
          index={index}
          query={query}
          lookup={lookup}
          onOpen={onOpen}
          onRetry={onRetry}
        />
      );
    case "trip":
      return <TwoStopResult lookup={lookup.value} onPick={onPick} />;
    case "trip_missing":
      return (
        <div className="lookup-message">
          <p>
            {lookup.reason === "offline"
              ? "A trip with two stops can only be looked up with a connection."
              : lookup.reason === "unavailable"
                ? "Search is unavailable right now, and the example routes have no trips with two stops."
                : "Trips with two stops cannot be searched here: only the example routes can."}
          </p>
          {lookup.reason !== "no_service" ? (
            <p className="route-status-actions">
              <button type="button" className="retry" onClick={onRetry}>
                Retry
              </button>
            </p>
          ) : null}
          <ConnectionOffers flights={query.flights} date={query.date} onPick={onPick} />
        </div>
      );
    case "ready":
      return (
        <>
          <ServiceResults
            lookup={lookup.value}
            query={query}
            onOpen={onOpen}
            records={
              <FlightRecordsView
                records={lookup.value.records}
                period={periodText(lookup.value.period)}
              />
            }
          />
          {lookup.value.matches.length > 0 ||
          lookup.value.using_either.length > 0 ||
          lookup.value.alternatives.length > 0 ||
          lookup.value.not_covered?.hub_pool ? (
            // Every "worked on" rate with its definition (specs/007 FR-015; specs/008 round 3).
            <Definition
              summary="What “worked” means"
              definition={index.definitions.find((d) => d.key === "connection_feasibility")}
            />
          ) : null}
        </>
      );
  }
}

function ExampleResults({
  index,
  query,
  lookup,
  onOpen,
  onRetry,
}: {
  index: ShowcaseIndex;
  query: TripQuery;
  lookup: Extract<LookupLoad, { state: "examples" }>;
  onOpen: (routeId: string, itineraryId: string) => void;
  onRetry: () => void;
}) {
  const period = periodText(index.period);
  return (
    <div className="lookup-message">
      <p>
        {lookup.reason === "unavailable"
          ? `Search is unavailable right now. Searching the example routes only${lookup.complete ? ", which are always available" : ""}.`
          : lookup.reason === "offline"
            ? "Searching all routes needs a connection. Searching the example routes only."
            : "Only the example routes can be searched here."}
        {query.date ? " The date is not checked against single days for the examples." : ""}
      </p>
      {lookup.reason !== "no_service" || !lookup.complete ? (
        <p className="route-status-actions">
          <button type="button" className="retry" onClick={onRetry}>
            Retry
          </button>
        </p>
      ) : null}
      {lookup.value.matches.length === 0 ? (
        <p>
          {query.flights.map(spaced).join(" then ")}{" "}
          {lookup.complete
            ? "is not on one of the example routes."
            : "could not be checked: not every example route could be loaded."}
        </p>
      ) : (
        <>
          {lookup.complete ? null : (
            <p>Not every example route could be loaded, so there may be more matches.</p>
          )}
          {lookup.value.swapped ? <p>The flights were in reverse order.</p> : null}
          <h3 className="results-heading">
            Example routes{lookup.complete ? " (always available)" : ""}
          </h3>
          <ol className="browse-list">
            {lookup.value.matches.map(({ routeId, itinerary }) => (
              <li key={itinerary.itinerary_id}>
                <button
                  type="button"
                  className="list-card"
                  onClick={() => {
                    onOpen(routeId, itinerary.itinerary_id);
                  }}
                >
                  <span className="list-card-title">
                    {routeId.replace("-", " to ")}: {itineraryName(itinerary)}
                  </span>
                  <span>{rateText(itinerary.result, period).text}</span>
                  <span>{timesText(itinerary)}</span>
                </button>
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  );
}

function matchTitle(m: LookupMatch): string {
  const airlines =
    m.airline === m.airline_out
      ? airlineName(m.airline)
      : `${airlineName(m.airline)} and ${airlineName(m.airline_out)}`;
  return `${m.origin} to ${m.dest}: ${airlines} via ${m.hub}`;
}

function ServiceResults({
  lookup,
  query,
  onOpen,
  records,
}: {
  lookup: Lookup;
  query: TripQuery;
  onOpen: (routeId: string, itineraryId: string) => void;
  /** The flights' own records: before any long list they would be lost under. */
  records: ReactNode;
}) {
  const period = periodText(lookup.period);
  const one = lookup.flights.length === 1;
  const names = lookup.flights.map((f) => `${f.airline} ${String(f.number)}`);
  switch (lookup.outcome) {
    case "number_not_in_data":
      return (
        <>
          <div className="lookup-message" role="alert">
            {lookup.flights
              .filter(
                // A link can name one number twice (specs/011 FR-012): said once.
                (f, i, all) =>
                  !f.in_data &&
                  all.findIndex((g) => g.airline === f.airline && g.number === f.number) === i,
              )
              .map((f) => (
                <p key={`${f.airline}${String(f.number)}`}>
                  {f.airline} {f.number} {notInData(period)}
                </p>
              ))}
          </div>
          {records}
        </>
      );
    case "no_covered_connection":
      return (
        <div className="lookup-message">
          {lookup.not_covered && lookup.swapped ? (
            <p>
              The flights were in reverse order: {lookup.not_covered.first.flight_number} comes
              first.
            </p>
          ) : null}
          {lookup.not_covered ? (
            <UncoveredPairView nc={lookup.not_covered} period={period} />
          ) : (
            <p role="alert">
              {names.length === 2
                ? "Both flights are in the data, but they do not form a covered one-stop itinerary."
                : `${names[0] ?? ""} is in the data, but on no covered one-stop itinerary.`}
            </p>
          )}
          {lookup.alternatives.length > 0 && lookup.not_covered ? (
            <>
              <h3 className="results-heading">
                Covered itineraries from {lookup.not_covered.first.origin} to{" "}
                {lookup.not_covered.second.dest}
              </h3>
              <MatchList
                matches={lookup.alternatives}
                period={period}
                lookup={lookup}
                onOpen={onOpen}
                plain
              />
              <p className="links">
                <a
                  href={`${import.meta.env.BASE_URL}?route=${lookup.not_covered.first.origin}-${lookup.not_covered.second.dest}`}
                >
                  {lookup.alternatives_total === 1
                    ? "The covered itinerary"
                    : `All ${String(lookup.alternatives_total)} covered itineraries`}{" "}
                  from {lookup.not_covered.first.origin} to {lookup.not_covered.second.dest}
                </a>
              </p>
            </>
          ) : null}
          {records}
          {lookup.using_either.length > 0 ? (
            <>
              <h3 className="results-heading">Covered itineraries that use either flight</h3>
              <MatchList
                matches={lookup.using_either}
                period={period}
                lookup={lookup}
                onOpen={onOpen}
              />
            </>
          ) : null}
        </div>
      );
    case "not_on_date":
      return (
        <div className="lookup-message">
          <p role="alert">
            {names.length === 2
              ? "These flights were not scheduled to connect"
              : "No itinerary that uses this flight was scheduled to connect"}{" "}
            on {query.date ? dayText(query.date) : "that day"}. The result over the whole period:
          </p>
          {one ? records : null}
          {one && lookup.records[0]?.legs.length ? (
            <h3 className="results-heading">Covered itineraries that use {names[0]}</h3>
          ) : null}
          <MatchList matches={lookup.matches} period={period} lookup={lookup} onOpen={onOpen} />
          {one ? null : records}
        </div>
      );
    case "found":
      return (
        <div className="lookup-message">
          {lookup.swapped ? (
            <p>
              The flights were in reverse order; showing {lookup.matches[0]?.origin ?? ""} to{" "}
              {lookup.matches[0]?.dest ?? ""}.
            </p>
          ) : null}
          {lookup.flights.length === 1 && lookup.total_matches > lookup.matches.length ? (
            <p>
              {lookup.total_matches} itineraries use {names[0]}. Showing the {lookup.matches.length}{" "}
              most reliable. Add the connecting flight or a date to narrow it.
            </p>
          ) : null}
          {one ? records : null}
          {one && lookup.records[0]?.legs.length ? (
            <h3 className="results-heading">Covered itineraries that use {names[0]}</h3>
          ) : null}
          <MatchList matches={lookup.matches} period={period} lookup={lookup} onOpen={onOpen} />
          {one ? null : records}
        </div>
      );
  }
}

/** What is known about the asked day: the connection and the numbers apart. */
export function onDateText(date: string, m: LookupMatch): string {
  const connected = tripDayText(date, m.on_date ?? "not_connected");
  return m.numbers_on_date
    ? `${connected}.`
    : `${connected}. The numbers asked for were not on these flights that day.`;
}

function MatchList({
  matches,
  period,
  lookup,
  onOpen,
  plain = false,
}: {
  matches: LookupMatch[];
  period: string;
  lookup: Lookup;
  onOpen: (routeId: string, itineraryId: string) => void;
  /** Alternatives found by route, not by the asked numbers: no statement about the day. */
  plain?: boolean;
}) {
  return (
    <ol className="browse-list">
      {matches.map((m) => {
        const rate = rateText(m.result, period);
        return (
          <li key={m.itinerary_id}>
            <button
              type="button"
              className="list-card"
              data-itinerary={m.itinerary_id}
              onClick={() => {
                onOpen(m.route_id, m.itinerary_id);
              }}
            >
              <span className="list-card-title">{matchTitle(m)}</span>
              <span
                className={rate.kind === "ok" ? "list-card-rate" : "list-card-rate insufficient"}
              >
                {lookup.history_month ? `Whole period: ${rate.text}` : rate.text}
              </span>
              {lookup.history_month ? (
                <span>{historyText(lookup.history_month, m.month)}</span>
              ) : null}
              {m.small_sample ? <span>{smallSampleText("Worked", m.small_sample)}.</span> : null}
              {!plain && lookup.date && m.on_date !== null ? (
                <span>{onDateText(lookup.date, m)}</span>
              ) : null}
              <span>
                {localTime(m.dep_local_min).text} to {localTime(m.arr_local_min).text}, local times
                · layover {duration(m.layover_min)}
              </span>
              <span>
                {m.legs
                  .map(
                    (l) =>
                      `${l.flight_number} (this number on ${shareText(l.share_of_days)} of the flight’s days)`,
                  )
                  .join("; ")}
              </span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}
