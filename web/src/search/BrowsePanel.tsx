// Browse covered itineraries between two airports (specs/007-route-search US1, FR-001 to FR-005).
import type {
  PairCoverage,
  ShowcaseIndex,
  ShowcaseItinerary,
  SmallSample,
  SmallSamples,
} from "@contract";
import { useEffect, useState } from "react";
import { itineraryName } from "../components/ItineraryCard";
import { useDataSource, useRouteView } from "../data";
import { duration, periodText, rateText } from "../format";
import { airlineName } from "../format/airlines";
import { timesText } from "../explorer/ItineraryList";
import { AirportCombobox } from "./AirportCombobox";
import { airportText, matchAirports } from "./airports";
import { type BrowseFilters, browseRows, NO_FILTERS, type TimeOfDay } from "./browse";
import { monthFor } from "./parse";
import { historyText, smallSampleText } from "./text";
import { TwoStopTrips } from "./TwoStop";
import { type SearchAirport, useSearchAirports } from "./useSearch";

/** Every arrival from `a`, with one stop or with two (specs/010 FR-009). */
const arrivalsOf = (a: SearchAirport): Set<string> => new Set([...a.destinations, ...a.twoStop]);

const arrivalCount = (n: number) => `${String(n)} arrival ${n === 1 ? "airport" : "airports"}`;

/** How many arrivals are covered, and how many of them only with two stops. */
function arrivalsText(from: SearchAirport): string {
  const only = from.twoStop.filter((c) => !from.destinations.includes(c)).length;
  const one = from.destinations.length;
  const name = airportText(from);
  if (one === 0) return `${arrivalCount(only)} can be reached from ${name}, only with two stops.`;
  return (
    `${arrivalCount(one)} ${one === 1 ? "has" : "have"} a covered one-stop itinerary from ${name}` +
    (only > 0 ? `, and ${String(only)} more only a trip with two stops.` : ".")
  );
}

export function Browse({
  index,
  onOpen,
}: {
  index: ShowcaseIndex;
  onOpen: (routeId: string, itineraryId: string) => void;
}) {
  const { airports, twoStopMissing, load, retry } = useSearchAirports(index);
  const [chosenFrom, setFrom] = useState<SearchAirport | null>(null);
  const [chosenTo, setTo] = useState<SearchAirport | null>(null);
  const loaded = airports.state === "ready" || airports.state === "examples";
  const list = loaded ? airports.value : [];
  // After a Retry the list can know more about the chosen airports.
  const current = (a: SearchAirport | null) => list.find((x) => x.code === a?.code) ?? a;
  const from = current(chosenFrom);
  const to = current(chosenTo);
  // FR-001: only airports with a covered itinerary in that direction.
  const departures = list.filter((a) => arrivalsOf(a).size > 0);
  const reached = new Set((from ? [from] : list).flatMap((o) => [...arrivalsOf(o)]));
  const arrivals = list.filter((a) => reached.has(a.code));

  return (
    <div className="browse">
      <div role="status" aria-live="polite" className="search-status">
        {airports.state === "waking" ? (
          <p>Waking the data service, this can take up to a minute.</p>
        ) : null}
        {airports.state === "examples" ? (
          <p>
            {airports.reason === "unavailable"
              ? "Search is unavailable right now, so only the example routes are offered."
              : airports.reason === "offline"
                ? "Searching all routes needs a connection, so only the example routes are offered."
                : "Only the example routes are available here."}
          </p>
        ) : null}
        {airports.state === "ready" && twoStopMissing ? (
          <p>Trips with two stops could not be loaded, so only one-stop itineraries are offered.</p>
        ) : null}
        {(airports.state === "examples" && airports.reason !== "no_service") ||
        (airports.state === "ready" && twoStopMissing) ? (
          <p className="route-status-actions">
            <button type="button" className="retry" onClick={retry}>
              Retry
            </button>
          </p>
        ) : null}
      </div>
      <div className="browse-airports">
        <AirportCombobox
          label="From"
          airports={departures}
          value={from}
          onFocus={load}
          empty={(text) =>
            loaded ? <p>No airport with covered departures matches “{text}”.</p> : null
          }
          onChange={(a) => {
            setFrom(a);
            if (a && to && !arrivalsOf(a).has(to.code)) setTo(null);
          }}
        />
        <AirportCombobox
          // A new departure starts the arrival afresh, so a dropped choice never stays
          // in the field (review round 2).
          key={from?.code ?? ""}
          label="To"
          airports={arrivals.filter((a) => a.code !== from?.code)}
          value={to}
          onFocus={load}
          onChange={setTo}
          empty={(text) => {
            if (!loaded) return null; // the list is still on its way: nothing to say yet
            const other = matchAirports(list, text, 1)[0];
            return from && other && other.code !== from.code ? (
              <NotCovered from={from} to={other} period={periodText(index.period)} />
            ) : (
              <p>No covered airport matches “{text}”.</p>
            );
          }}
        />
      </div>
      {from && !to ? <p className="muted">{arrivalsText(from)}</p> : null}
      {from && to ? (
        <BrowseResults
          key={`${from.code}-${to.code}`}
          index={index}
          from={from}
          to={to}
          onOpen={onOpen}
        />
      ) : null}
      {from && to && from.twoStop.includes(to.code) ? (
        <TwoStopTrips
          key={`two-stop-${from.code}-${to.code}`}
          origin={from.code}
          dest={to.code}
          filtered={from.destinations.includes(to.code)}
        />
      ) : null}
    </div>
  );
}

/** FR-004: why a pair can have no covered itinerary; with the service, what is covered near it
 * (specs/008 US4): the other direction, and the hubs serving each end. */
function NotCovered({
  from,
  to,
  period,
}: {
  from: SearchAirport;
  to: SearchAirport;
  period: string;
}) {
  const facts = usePairCoverage(from.code, to.code);
  return (
    <>
      <p>
        No one-stop itinerary from {airportText(from)} to {airportText(to)} is covered in {period}.
        That happens when no one-stop trip between them is sold as one ticket often enough in the
        ticket sample, or when the flights connected on too few days to count.
      </p>
      {facts?.reverse_covered ? (
        <p>
          The other direction is covered:{" "}
          <a href={`${import.meta.env.BASE_URL}?route=${to.code}-${from.code}`}>
            {airportText(to)} to {airportText(from)}
          </a>
          .
        </p>
      ) : null}
      {facts ? (
        <p>
          {facts.hubs_from_origin.length > 0
            ? `Covered itineraries from ${from.code} connect at ${facts.hubs_from_origin.join(", ")}.`
            : `No covered one-stop itinerary leaves from ${from.code}.`}{" "}
          {facts.hubs_to_dest.length > 0
            ? `Covered itineraries to ${to.code} connect at ${facts.hubs_to_dest.join(", ")}.`
            : `No covered one-stop itinerary arrives at ${to.code}.`}
        </p>
      ) : null}
    </>
  );
}

function usePairCoverage(origin: string, dest: string): PairCoverage | null {
  const source = useDataSource();
  const [facts, setFacts] = useState<{ key: string; value: PairCoverage } | null>(null);
  const key = `${origin}-${dest}`;
  useEffect(() => {
    let live = true;
    void source.search?.pairCoverage?.(origin, dest).then((r) => {
      if (live && r.ok) setFacts({ key, value: r.value });
    });
    return () => {
      live = false;
    };
  }, [source.search, origin, dest, key]);
  return facts?.key === key ? facts.value : null;
}

/** Small-sample counts of a route's thin itineraries (specs/008 US3), when the service has them. */
function useSmallSamples(routeId: string, wanted: boolean): SmallSamples["items"] {
  const source = useDataSource();
  const [items, setItems] = useState<{ key: string; value: SmallSamples["items"] } | null>(null);
  useEffect(() => {
    if (!wanted) return;
    let live = true;
    void source.search?.smallSamples?.(routeId).then((r) => {
      if (live && r.ok) setItems({ key: routeId, value: r.value.items });
    });
    return () => {
      live = false;
    };
  }, [source.search, routeId, wanted]);
  return items?.key === routeId ? items.value : {};
}

const MINIMUMS = [0.5, 0.7, 0.8, 0.9];
const TIMES: { value: TimeOfDay; label: string }[] = [
  { value: "morning", label: "Morning (before 12:00)" },
  { value: "afternoon", label: "Afternoon (12:00–17:59)" },
  { value: "evening", label: "Evening (18:00 or later)" },
];

function BrowseResults({
  index,
  from,
  to,
  onOpen,
}: {
  index: ShowcaseIndex;
  from: SearchAirport;
  to: SearchAirport;
  onOpen: (routeId: string, itineraryId: string) => void;
}) {
  const routeId = `${from.code}-${to.code}`;
  const route = useRouteView(routeId);
  const thin =
    route.state === "ready" &&
    route.view.route.itineraries.some((i) => i.result.status === "insufficient_data");
  const small = useSmallSamples(routeId, thin);
  const [filters, setFilters] = useState<BrowseFilters>(NO_FILTERS);
  const set = (patch: Partial<BrowseFilters>) => {
    setFilters((f) => ({ ...f, ...patch }));
  };

  if (route.state === "loading") return <p className="muted">Loading itineraries…</p>;
  if (route.state === "waking") {
    return (
      <p role="status" aria-live="polite">
        Waking the data service, this can take up to a minute.
      </p>
    );
  }
  if (route.state === "not_covered" || route.state === "reverse_covered") {
    return (
      <div role="alert">
        <NotCovered from={from} to={to} period={periodText(index.period)} />
      </div>
    );
  }
  if (route.state === "unavailable" || route.state === "offline") {
    return (
      <div role="alert" className="route-status">
        <p>
          {route.state === "offline"
            ? "These itineraries need a connection."
            : "Search is unavailable right now."}
        </p>
        <button type="button" onClick={route.retry}>
          Retry
        </button>
      </div>
    );
  }
  if (route.state === "error") {
    return <p role="alert">The itineraries could not be loaded.</p>;
  }
  if (route.state !== "ready") {
    return (
      <p role="alert">
        Only the example routes are available here. {airportText(from)} to {airportText(to)} is not
        one of them.
      </p>
    );
  }

  const period = route.view.route.period;
  const got = browseRows(route.view.route, filters);
  const total = route.view.route.itineraries.length;
  const history = filters.date ? monthFor(filters.date, period) : null;
  const def = index.definitions.find((d) => d.key === "connection_feasibility");

  return (
    <section className="browse-results" aria-labelledby="browse-heading">
      <h3 id="browse-heading">
        {airportText(from)} to {airportText(to)}: {total} covered one-stop{" "}
        {total === 1 ? "itinerary" : "itineraries"}
      </h3>
      <fieldset className="browse-filters">
        <legend>Narrow the list</legend>
        <label>
          Airline
          <select
            value={filters.airlines[0] ?? ""}
            onChange={(e) => {
              set({ airlines: e.target.value ? [e.target.value] : [] });
            }}
          >
            <option value="">Any airline</option>
            {got.airlines.map((a) => (
              <option key={a} value={a}>
                {airlineName(a)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Connecting at
          <select
            value={filters.hubs[0] ?? ""}
            onChange={(e) => {
              set({ hubs: e.target.value ? [e.target.value] : [] });
            }}
          >
            <option value="">Any hub</option>
            {got.hubs.map((h) => (
              <option key={h} value={h}>
                {h}
              </option>
            ))}
          </select>
        </label>
        <label>
          Departure
          <select
            value={filters.times[0] ?? ""}
            onChange={(e) => {
              set({ times: e.target.value ? [e.target.value as TimeOfDay] : [] });
            }}
          >
            <option value="">Any time</option>
            {TIMES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Worked on at least
          <select
            value={filters.minRate === null ? "" : String(filters.minRate)}
            onChange={(e) => {
              set({ minRate: e.target.value ? Number(e.target.value) : null });
            }}
          >
            <option value="">Any share of days</option>
            {MINIMUMS.map((m) => (
              <option key={m} value={m}>
                {Math.round(m * 100)}% of days
              </option>
            ))}
          </select>
        </label>
        <label>
          Date
          <input
            type="date"
            value={filters.date ?? ""}
            onChange={(e) => {
              set({ date: e.target.value || null });
            }}
          />
        </label>
      </fieldset>
      <p role="status" aria-live="polite" className="muted">
        {got.hidden > 0
          ? `Showing ${String(got.rows.length)} of ${String(total)}; the filters hide ${String(got.hidden)}.`
          : `Showing all ${String(total)}, the most reliable first.`}
        {got.hiddenInsufficient > 0
          ? ` A minimum excludes the ${String(got.hiddenInsufficient)} with insufficient data.`
          : ""}
        {filters.date && history === null
          ? " Only itineraries that were scheduled to connect that day, and whose day is counted, are shown. Whether they did is not shown here."
          : ""}
      </p>
      {history !== null ? (
        <p className="note">
          The date is outside the data period ({periodText(period)}): each itinerary shows its
          history for the same month in the period, not a forecast.
        </p>
      ) : null}
      <ol className="browse-list">
        {got.rows.map((it) => (
          <BrowseRow
            key={it.itinerary_id}
            it={it}
            period={periodText(period)}
            history={history}
            definition={def?.text}
            small={small[it.itinerary_id]}
            onOpen={() => {
              onOpen(routeId, it.itinerary_id);
            }}
          />
        ))}
      </ol>
    </section>
  );
}

function BrowseRow({
  it,
  period,
  history,
  definition,
  small,
  onOpen,
}: {
  it: ShowcaseItinerary;
  period: string;
  history: string | null;
  definition: string | undefined;
  small: SmallSample | undefined;
  onOpen: () => void;
}) {
  const rate = rateText(it.result, period);
  const month = history ? it.monthly.find((m) => m.month === history) : undefined;
  return (
    <li>
      <button type="button" className="list-card" data-itinerary={it.itinerary_id} onClick={onOpen}>
        <span className="list-card-title">{itineraryName(it)}</span>
        <span className={rate.kind === "ok" ? "list-card-rate" : "list-card-rate insufficient"}>
          {rate.text}
        </span>
        {small ? <span>{smallSampleText("Worked", small)}.</span> : null}
        {history ? <span>{historyText(history, month)}</span> : null}
        <span>{timesText(it)}</span>
        <span>
          Layover {duration(it.schedule.layover_min)} at {it.hub}
        </span>
        {definition ? <span className="visually-hidden">{definition}</span> : null}
      </button>
    </li>
  );
}
