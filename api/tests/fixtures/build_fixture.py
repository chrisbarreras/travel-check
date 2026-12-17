"""The API test database (specs/006 research R10).

Built with the pipeline's own writer from public data only:
- the 12 showcase routes of the tests' fixed examples. LIT-LGA's document lists one
  itinerary more than its file, as real showcase routes do: a file shows at most 12 of a
  route's itineraries, the API every one (FR-004's subset rule, review round 1);
- synthetic routes outside the showcase, so the transfer-time cross-check covers at least
  20 routes (SC-003). LIT-BOS has an itinerary with enough days and one with too few; the
  others vary the daily series: all cancelled, diverted days, one day only, every day
  feasible, tight slack, and a long series near the threshold.
The showcase routes also give reverse-direction cases, for example LGA-LIT.

Run ``uv run python -m tests.fixtures.build_fixture`` from ``api/`` to write it to
api/data/ (the image test uses that copy); the tests build their own once per session.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import duckdb
from flight_pipeline import serve_search
from flight_pipeline.api_models import DataVersion
from flight_pipeline.serve import (
    SCHEMA_VERSION,
    DatabaseWriter,
    ServeMeta,
    content_digest,
    route_doc,
)
from flight_pipeline.showcase.models import (
    DailySeries,
    DataPeriod,
    FailureBreakdown,
    Rate,
    RouteFile,
    Schedule,
    ShowcaseIndex,
    ShowcaseItinerary,
)

from tests.fixtures import two_stop

REPO = Path(__file__).resolve().parents[3]
# The tests' fixed examples, not the published ones (specs/011 D53).
SHOWCASE = REPO / "shared" / "test-cases" / "showcase"
FIXTURE = REPO / "api" / "data" / "travelcheck.duckdb"
SYNTHETIC_ROUTE = "LIT-BOS"
THIN_ITINERARY = "LIT-ATL-BOS:SYNTHETIC-THIN"
EXTENDED_SHOWCASE = "LIT-LGA"
EXTRA_ITINERARY = "LIT-ATL-LGA:SYNTHETIC-EXTRA"
MIN_SAMPLE = 30
# Search cases (specs/007-route-search T009). The first ATL itinerary of LIT-LGA flies
# DL1565 then DL557; for its first 30 days the inbound slot flew as DL2565 instead.
CHANGED_SLOT = "LIT-ATL:DL0530"
CHANGED_NUMBER = ("DL", 2565)
CHANGED_DAYS = 30
# SJC-LGA's synthetic itinerary flies DL8101 then DL8102, which leaves the day after.
OVERNIGHT_ROUTE = "SJC-LGA"
OVERNIGHT_NUMBERS = (("DL", 8101), ("DL", 8102))
# MCO-BOS's synthetic itinerary flies DL8001 then DL8002, which also flew on 10 more days
# without forming a connection (days 300 to 309 of the period).
NOT_ON_DATE_ROUTE = "MCO-BOS"
NOT_ON_DATE_NUMBERS = (("DL", 8001), ("DL", 8002))
NOT_ON_DATE_FIRST_DAY = 300
# specs/011 FR-009: on day 305 they were scheduled to connect, but actual times are missing;
# DL8101 also flies on the last day, and its outbound would leave after the period.
NOT_COUNTED_DAY = 305
LAST_DAY = 364
OTHER_DAYS: dict[str, tuple[list[int], list[int]]] = {
    NOT_ON_DATE_ROUTE: ([NOT_COUNTED_DAY], []),
    OVERNIGHT_ROUTE: ([], [LAST_DAY]),
}
# In the on-time data, on no slot of a covered itinerary.
UNCOVERED_NUMBER = ("DL", 4444)
# specs/008-coverage-fallbacks: (slot, airline, number, origin, dest, dep, arr, days).
FALLBACK_DAYS = 40
FALLBACK_SLOTS = [
    # no meeting airport: DL7001 lands at ATL, DL7002 leaves from SEA
    ("FB-7001", "DL", 7001, "LIT", "ATL", 360, 480, FALLBACK_DAYS),
    ("FB-7002", "DL", 7002, "SEA", "LGA", 600, 1080, FALLBACK_DAYS),
    # meeting at MEM, where no connection is covered
    ("FB-7011", "DL", 7011, "LIT", "MEM", 360, 450, FALLBACK_DAYS),
    ("FB-7012", "DL", 7012, "MEM", "LGA", 510, 720, FALLBACK_DAYS),
    # meeting at ATL with a 15-minute layover
    ("FB-7021", "DL", 7021, "LIT", "ATL", 360, 480, FALLBACK_DAYS),
    ("FB-7022", "DL", 7022, "ATL", "LGA", 495, 630, FALLBACK_DAYS),
    # meeting at ATL with a 60-minute morning layover, never built: not sold or too rare
    ("FB-7031", "DL", 7031, "LIT", "ATL", 360, 480, FALLBACK_DAYS),
    ("FB-7032", "DL", 7032, "ATL", "BOS", 540, 690, FALLBACK_DAYS),
    # one number on two legs
    ("FB-7041a", "DL", 7041, "LIT", "ATL", 360, 480, FALLBACK_DAYS),
    ("FB-7041b", "DL", 7041, "ATL", "LGA", 600, 720, FALLBACK_DAYS - 10),
    # a thin record: 10 days
    ("FB-7051", "DL", 7051, "LIT", "ATL", 360, 480, 10),
    # review round 1: records at 4, 5, 29 and 30 days
    ("FB-7061", "DL", 7061, "LIT", "ATL", 360, 480, 4),
    ("FB-7062", "DL", 7062, "LIT", "ATL", 360, 480, 5),
    ("FB-7063", "DL", 7063, "LIT", "ATL", 360, 480, 29),
    ("FB-7064", "DL", 7064, "LIT", "ATL", 360, 480, 30),
    # cancellations, a diversion and days with no arrival time (see search_source)
    ("FB-7071", "DL", 7071, "LIT", "ATL", 360, 480, FALLBACK_DAYS),
    # an evening pair at ATL with a 2.5-hour layover: a hub pool with too few itineraries
    ("FB-7081", "DL", 7081, "LIT", "ATL", 1140, 1260, FALLBACK_DAYS),
    ("FB-7082", "DL", 7082, "ATL", "BOS", 1410, 1530 - 1440, FALLBACK_DAYS),
    # Delta into ATL, then United out: the builder never pairs them
    ("FB-7091", "DL", 7091, "LIT", "ATL", 360, 480, FALLBACK_DAYS),
    ("FB-7092", "UA", 7092, "ATL", "LGA", 560, 700, FALLBACK_DAYS),
    # back to the origin
    ("FB-7101", "DL", 7101, "LIT", "ATL", 360, 480, FALLBACK_DAYS),
    ("FB-7102", "DL", 7102, "ATL", "LIT", 560, 650, FALLBACK_DAYS),
    # partners AA and AS with 35 minutes: under the 45-minute partner minimum
    ("FB-7111", "AA", 7111, "LIT", "ATL", 360, 480, FALLBACK_DAYS),
    ("FB-7112", "AS", 7112, "ATL", "SEA", 515, 800, FALLBACK_DAYS),
    # review round 5: 4 days with cancellations (below the floor), and 10 days with one; a
    # flight that meets only the last, 12th leg of DL7141
    ("FB-7151", "DL", 7151, "LIT", "ATL", 360, 480, 4),
    ("FB-7152", "DL", 7152, "LIT", "ATL", 360, 480, 10),
    *[
        (f"FB-7141-{k:02d}", "DL", 7141, "LIT", f"Y{k:02d}", 300 + 60 * k, 360 + 60 * k, 40)
        for k in range(11)
    ],
    ("FB-7141-11", "DL", 7141, "LIT", "ATL", 1020, 1100, 40),
    ("FB-7142", "DL", 7142, "ATL", "LGA", 1170, 1300, FALLBACK_DAYS),
    # review round 3: DL7132 leaves ATL 3 h 29 min before DL7131 arrives
    ("FB-7131", "DL", 7131, "LIT", "ATL", 700, 834, FALLBACK_DAYS),
    ("FB-7132", "DL", 7132, "ATL", "LGA", 625, 760, FALLBACK_DAYS),
    # review round 2: a number on 12 legs, each to its own placeholder airport (the response
    # shows 10, with the total)
    *[
        (f"FB-7121-{k:02d}", "DL", 7121, "LIT", f"Z{k:02d}", 300 + 60 * k, 360 + 60 * k, 20 + k)
        for k in range(12)
    ],
]


def version() -> DataVersion:
    m = json.loads((SHOWCASE / "manifest.json").read_text(encoding="utf-8"))
    return DataVersion(
        code_version=m["code_version"],
        git_commit=m["git_commit"],
        config_sha256=m["config_sha256"],
        notes_sha256=m["notes_sha256"],
    )


def showcase_routes() -> list[RouteFile]:
    return [
        RouteFile.model_validate_json(p.read_bytes())
        for p in sorted((SHOWCASE / "routes").glob("*.json"))
    ]


def series(base: ShowcaseItinerary, iid: str, outcome: str, slack: Sequence[int | None]):  # type: ignore[no-untyped-def]
    """``base`` with another daily series, and the result and failures it implies."""
    n = len(outcome)
    feasible = outcome.count("F")
    counts = {
        "too_little_time": outcome.count("T"),
        "cancelled": outcome.count("C"),
        "diverted": outcome.count("D"),
    }
    top = max(counts.values())
    dominant = "none" if top == 0 else next(k for k, v in counts.items() if v == top)
    ok = n >= MIN_SAMPLE
    return base.model_copy(
        update={
            "itinerary_id": iid,
            "result": Rate(
                status="ok" if ok else "insufficient_data",
                rate=((2 * feasible * 10**6 + n) // (2 * n)) / 10**6 if ok else None,
                paired_days=n,
                count_feasible=feasible,
                definition="connection_feasibility",
            ),
            "failures": FailureBreakdown(**counts, dominant=dominant),  # pyright: ignore[reportArgumentType]
            "daily": DailySeries(day_offset=list(range(n)), slack_min=list(slack), outcome=outcome),
            "monthly": [],
            "faster_alternatives": [],
            "connecting_options": [],
        }
    )


def overnight(it: ShowcaseItinerary) -> ShowcaseItinerary:
    """``it`` with a schedule that arrives at the hub at 23:00 and leaves at 06:00."""
    s = it.schedule
    hub_arr, layover = 23 * 60, 7 * 60
    hub_dep = (hub_arr + layover) % 1440
    schedule = s.model_copy(
        update={
            "dep_local_min": hub_arr - s.inbound_min,
            "hub_arr_local_min": hub_arr,
            "layover_min": layover,
            "hub_dep_local_min": hub_dep,
            "arr_local_min": (hub_dep + s.outbound_min) % 1440,
            "travel_min": s.inbound_min + layover + s.outbound_min,
        }
    )
    return it.model_copy(update={"schedule": Schedule.model_validate(schedule.model_dump())})


def _first(route: RouteFile, hub: str | None = None) -> ShowcaseItinerary:
    return next(i for i in route.itineraries if hub is None or i.hub == hub)


def synthetic_routes(by_id: dict[str, RouteFile]) -> list[RouteFile]:
    """Routes outside the showcase, each built from a real itinerary of a showcase route with
    the same hub, so every airport is in the index."""
    lit = by_id["LIT-LGA"]
    atl = _first(lit, "ATL")
    specs: list[tuple[str, str, list[ShowcaseItinerary]]] = []

    ok = atl.model_copy(
        update={
            "itinerary_id": "LIT-ATL-BOS:SYNTHETIC-OK",
            "faster_alternatives": [],
            "connecting_options": [],
        }
    )
    thin = series(atl, THIN_ITINERARY, "F" * 8 + "TT", [60] * 8 + [5, 5])
    specs.append((SYNTHETIC_ROUTE, "LIT-LGA", [ok, thin]))

    def variant(route_id: str, source: str, outcome: str, slack: Sequence[int | None]) -> None:
        base = _first(by_id[source])
        origin, dest = route_id.split("-")
        iid = f"{origin}-{base.hub}-{dest}:SYNTHETIC"
        specs.append((route_id, source, [series(base, iid, outcome, slack)]))

    variant("COS-BOS", "COS-LGA", "C" * 40, [None] * 40)
    variant("SAT-BOS", "SAT-LGA", "FD" * 20, [50, None] * 20)
    variant("SMF-LGA", "SMF-DFW", "F", [70])
    variant("SJC-LGA", "SJC-ATL", "F" * 60, [90] * 60)
    variant("IAH-BOS", "IAH-LGA", "T" * 15 + "F" * 25, [30] * 15 + [46] * 25)
    variant(
        "MCO-BOS",
        "MCO-LAS",
        "".join("F" if k % 3 else "T" for k in range(300)),
        [45 + (k % 7) - 3 for k in range(300)],
    )
    variant("HNL-LGA", "HNL-BOS", "FTCF" * 10, [80, 20, None, 44] * 10)
    # specs/008 review round 1: thin itineraries at the floor (5 days) and just under the
    # minimum (29 days), for small samples end to end.
    variant("HNL-SFO", "HNL-BOS", "FFFFT", [80, 80, 80, 80, 20])
    variant("SMF-BOS", "SMF-DFW", "F" * 25 + "T" * 4, [70] * 25 + [10] * 4)
    # review round 3: just below the floor (4 days) and at the minimum (30 days)
    variant("COS-SFO", "COS-LGA", "FFFT", [80, 80, 80, 20])
    variant("SAT-SFO", "SAT-LGA", "F" * 24 + "T" * 6, [70] * 24 + [10] * 6)

    # SJC-LGA connects overnight at the hub: arrives 23:00, leaves 06:00 the next day, as its
    # search data says (OVERNIGHT_ROUTE; specs/007 review round 1).
    for k, (route_id, source, its) in enumerate(specs):
        if route_id == OVERNIGHT_ROUTE:
            specs[k] = (route_id, source, [overnight(i) for i in its])

    out: list[RouteFile] = []
    for route_id, source, its in specs:
        used = {n for i in its for m in i.monthly for n in m.note_ids}
        out.append(
            RouteFile(
                route_id=route_id,
                period=by_id[source].period,
                itineraries=its,
                comparisons=[],
                disruption_notes=[n for n in by_id[source].disruption_notes if n.note_id in used],
            )
        )
    return out


def extended(route: RouteFile) -> RouteFile:
    """A showcase route's document with one itinerary more than its file (FR-004)."""
    extra = route.itineraries[0].model_copy(
        update={
            "itinerary_id": EXTRA_ITINERARY,
            "faster_alternatives": [],
            "connecting_options": [],
        }
    )
    return route.model_copy(update={"itineraries": [*route.itineraries, extra]})


def build(path: Path = FIXTURE) -> str:
    """Write the fixture database; returns its content digest."""
    index = ShowcaseIndex.model_validate_json((SHOWCASE / "index.json").read_bytes())
    airports = {a.code: a for a in index.airports}
    routes = showcase_routes()
    by_id = {r.route_id: r for r in routes}
    docs = [
        route_doc(
            extended(r) if r.route_id == EXTENDED_SHOWCASE else r,
            airports,
            version(),
            showcase=True,
        )
        for r in routes
    ]
    docs += [route_doc(r, airports, version(), showcase=False) for r in synthetic_routes(by_id)]
    writer = DatabaseWriter(path)
    writer.add(sorted(docs, key=lambda d: d.route_id))
    meta = ServeMeta(
        schema_version=SCHEMA_VERSION,
        data_version=version(),
        built_at="2026-11-28T00:00:00+00:00",
        period=index.period,
        assumptions=index.assumptions,
        measurements={
            "itineraries": sum(d.itinerary_count for d in docs),
            "routes": len(docs),
            "largest_route": writer.largest[1],
            "largest_route_bytes": writer.largest[0],
            "document_bytes": writer.document_bytes,
            "duration_s": 0.0,
        },
    )
    ids = {r.route_id: r.itineraries[0].itinerary_id for r in synthetic_routes(by_id)}
    writer.add_other_days([(ids[r], *OTHER_DAYS[r]) for r in sorted(OTHER_DAYS)])
    used = sorted({c for d in docs for c in (d.origin, d.dest, *d.hubs)})
    writer.finish(meta, [airports[c] for c in used])
    documented = [r for r in routes if r.route_id != EXTENDED_SHOWCASE]
    documented += [extended(by_id[EXTENDED_SHOWCASE]), *synthetic_routes(by_id)]
    source = duckdb.connect()
    search_source(source, documented, index.period)
    serve_search.build(path, source)
    source.close()
    two_stop.add_trips(path, index.period)
    return content_digest(path)


def search_source(
    con: duckdb.DuckDBPyConnection, routes: list[RouteFile], period: DataPeriod
) -> None:
    """Stage outputs for the search tables, from the documents, with the cases above."""
    serve_search.source_from_routes(con, routes, period)
    con.execute(
        "UPDATE slots_days SET flight_number = ? "
        "WHERE slot_id = ? AND service_date < ?::DATE + ?::INTEGER",
        [CHANGED_NUMBER[1], CHANGED_SLOT, period.start, CHANGED_DAYS],
    )
    for route_id, (first, second) in (
        (OVERNIGHT_ROUTE, OVERNIGHT_NUMBERS),
        (NOT_ON_DATE_ROUTE, NOT_ON_DATE_NUMBERS),
    ):
        origin, dest = route_id.split("-")
        for leg, (airline, number) in (("in", first), ("out", second)):
            con.execute(
                "UPDATE slots_days SET marketing_airline = ?, flight_number = ? "
                "WHERE slot_id LIKE ?",
                [airline, number, f"{origin}-%-{dest}:SYNTHETIC:{leg}"],
            )
    origin, dest = OVERNIGHT_ROUTE.split("-")
    con.execute(
        "UPDATE slots_days SET service_date = service_date + 1 WHERE slot_id LIKE ?",
        [f"{origin}-%-{dest}:SYNTHETIC:out"],
    )
    inbound = f"{origin}-%-{dest}:SYNTHETIC:in"
    con.execute(
        "UPDATE slots SET scheduled_days = scheduled_days + 1 WHERE slot_id LIKE ?", [inbound]
    )
    con.execute(
        "INSERT INTO slots_days SELECT slot_id, ?::DATE + ?::INTEGER, ?, ? "
        "FROM slots WHERE slot_id LIKE ?",
        [period.start, LAST_DAY, *OVERNIGHT_NUMBERS[0], inbound],
    )
    origin, dest = NOT_ON_DATE_ROUTE.split("-")
    for leg, (airline, number) in zip(("in", "out"), NOT_ON_DATE_NUMBERS, strict=True):
        pattern = f"{origin}-%-{dest}:SYNTHETIC:{leg}"
        con.execute(
            "UPDATE slots SET scheduled_days = scheduled_days + 10 WHERE slot_id LIKE ?",
            [pattern],
        )
        con.execute(
            "INSERT INTO slots_days SELECT slot_id, ?::DATE + d::INTEGER, ?, ? "
            "FROM slots, range(?, ?) t(d) WHERE slot_id LIKE ?",
            [
                period.start,
                airline,
                number,
                NOT_ON_DATE_FIRST_DAY,
                NOT_ON_DATE_FIRST_DAY + 10,
                pattern,
            ],
        )
    con.execute("INSERT INTO slots VALUES ('UNCOVERED', 10)")
    con.execute(
        "INSERT INTO slots_days SELECT 'UNCOVERED', ?::DATE + d::INTEGER, ?, ? FROM range(10) t(d)",
        [period.start, *UNCOVERED_NUMBER],
    )
    # specs/008: flights on no covered itinerary, one pair per not-covered reason, a number on
    # two legs and a thin record. Each flies FALLBACK_DAYS days unless stated.
    for slot, airline, number, origin, dest, dep, arr, days in FALLBACK_SLOTS:
        con.execute("INSERT INTO slots VALUES (?, ?)", [slot, days])
        con.execute("INSERT INTO slot_times VALUES (?, ?, ?, ?, ?)", [slot, origin, dest, dep, arr])
        con.execute(
            "INSERT INTO slots_days SELECT ?, ?::DATE + d::INTEGER, ?, ? FROM range(?) t(d)",
            [slot, period.start, airline, number, days],
        )
    serve_search.flights_from_slots(con)
    con.execute(
        "UPDATE flights SET cancelled = true, actual_arr_utc = NULL "
        "WHERE (flight_number = 7151 AND service_date < ?::DATE + 2) "
        "OR (flight_number = 7152 AND service_date = ?::DATE)",
        [period.start, period.start],
    )
    # DL7071: cancelled on days 0-2, diverted on day 3, no arrival time on days 4-5.
    con.execute(
        "UPDATE flights SET cancelled = true, actual_arr_utc = NULL "
        "WHERE flight_number = 7071 AND service_date < ?::DATE + 3",
        [period.start],
    )
    con.execute(
        "UPDATE flights SET diverted = true, actual_arr_utc = NULL "
        "WHERE flight_number = 7071 AND service_date = ?::DATE + 3",
        [period.start],
    )
    con.execute(
        "UPDATE flights SET actual_arr_utc = NULL WHERE flight_number = 7071 "
        "AND service_date IN (?::DATE + 4, ?::DATE + 5)",
        [period.start, period.start],
    )
    two_stop.add_flights(con, period)


if __name__ == "__main__":
    print(build())
