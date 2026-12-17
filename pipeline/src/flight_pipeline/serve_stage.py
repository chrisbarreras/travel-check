"""The ``serve`` stage: the API database of every built itinerary (specs/006-risk-api
research R1-R4, FR-001 to FR-004).

The Phase 1 method runs unchanged over every origin/destination pair, in batches of origin
airports so memory stays bounded: daily matching, the default-scenario classification and
results, the traveler insights (paired intervals computed in parallel), then each route's
complete document, assembled by the same code as the showcase files. Showcase routes keep
their curated comparisons from the published files, and every itinerary they publish must
come out identical (FR-004).
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

import duckdb
from pydantic import BaseModel

from flight_pipeline import serve_search, two_stop
from flight_pipeline.api_models import DataVersion
from flight_pipeline.config import Config, load_disruption_notes
from flight_pipeline.fallbacks import parameters_for
from flight_pipeline.feasibility import classify, daily_slack, flight_instances, itinerary_results
from flight_pipeline.insights.build import ItineraryData, SlotData, build_insights
from flight_pipeline.itineraries import build_itineraries
from flight_pipeline.models import (
    CurationMeta,
    DailyOutcome,
    HubSelectionMeta,
    Itinerary,
    ItineraryDay,
    ItineraryResult,
    NonstopMedian,
    ScheduleSlot,
    SoldTwoStop,
)
from flight_pipeline.prepare.db1b import extracted_csvs, load_sold_two_stop
from flight_pipeline.providers.airports import airport_infos
from flight_pipeline.providers.bts_db1b import quarter_key
from flight_pipeline.sensitivity import scenario_id
from flight_pipeline.serve import (
    DATABASE_NAME,
    SCHEMA_VERSION,
    DatabaseWriter,
    OtherDays,
    RouteDoc,
    ServeMeta,
    content_digest,
    route_doc,
    showcase_problems,
    utc_now,
    validate_database,
)
from flight_pipeline.showcase import assemble
from flight_pipeline.showcase.models import AirportInfo, RouteFile
from flight_pipeline.showcase.publish import notes_for_route, validation_context
from flight_pipeline.stages import (
    _defaults,  # pyright: ignore[reportPrivateUsage]
    _sha256,  # pyright: ignore[reportPrivateUsage]
    _tight,  # pyright: ignore[reportPrivateUsage]
    derived,
    load_flights,
    load_slots,
    read_json,
    write_json,
)
from flight_pipeline.storage import read_models, read_table, write_table

SERVE_MANIFEST = "serve_manifest.json"
# The derived files the stage reads (FR-003: their checksums go in the manifest).
SERVE_INPUTS = (
    "flights.parquet",
    "sold_routings.parquet",
    "sold_two_stop.parquet",
    "slots.parquet",
    "slots_days.parquet",
    "slots_changes.parquet",
    "itineraries.parquet",
    "nonstop.parquet",
    "hub_selection.json",
    "curation.json",
)


class ServeError(ValueError):
    """The stage cannot produce a database that matches the published data. Exit code 1."""


def plan_batches(origins: Sequence[str], size: int) -> list[list[str]]:
    """Origins in sorted order, cut into batches of ``size``: every origin exactly once."""
    if size < 1:
        raise ValueError("batch size must be at least 1")
    ordered = sorted(set(origins))
    return [ordered[i : i + size] for i in range(0, len(ordered), size)]


# What the published data depends on: if none of it changed between the commit the showcase
# files were published at and now, the API data built now is the same build.
BUILD_INPUTS = ("pipeline/src", "pipeline/pyproject.toml", "pipeline/uv.lock", "config")


def published_version(cfg: Config) -> DataVersion:
    """The data version of the published showcase files, from their manifest."""
    path = cfg.path(cfg.showcase.output_dir) / "manifest.json"
    if not path.exists():
        raise ServeError(f"{path} not found: run `publish` before `serve`")
    m = json.loads(path.read_text(encoding="utf-8"))
    return DataVersion(
        code_version=m["code_version"],
        git_commit=m["git_commit"],
        config_sha256=m["config_sha256"],
        notes_sha256=m["notes_sha256"],
    )


def build_inputs_changed(repo_root: Path, since: str) -> bool:
    """Whether the pipeline code, its lock or the configuration changed since ``since``.
    Outside git both sides are "unknown" and nothing can be compared (test runs); an unknown
    commit inside git counts as changed."""
    if since == "unknown":
        return assemble.code_identity(repo_root)[1] != "unknown"
    done = subprocess.run(
        ["git", "diff", "--quiet", since, "--", *BUILD_INPUTS],
        cwd=repo_root,
        capture_output=True,
        check=False,
    )
    return done.returncode != 0


def data_version(cfg: Config, config_path: Path) -> DataVersion:
    """The API data's version: the published showcase files' (FR-012), after checking that
    this run's code version, configuration and notes are theirs, and that no pipeline code
    or configuration changed since the commit they were published at (review round 1)."""
    published = published_version(cfg)
    version, _ = assemble.code_identity(cfg.repo_root)
    here = DataVersion(
        code_version=version,
        git_commit=published.git_commit,
        config_sha256=_sha256(config_path),
        notes_sha256=_sha256(cfg.path(cfg.notes.disruption_file)),
    )
    if here != published or build_inputs_changed(cfg.repo_root, published.git_commit):
        raise ServeError(
            "the showcase files were published from another configuration, notes or code: "
            "run `publish` again, then `serve`"
        )
    return here


def _rows[M: BaseModel](con: duckdb.DuckDBPyConnection, sql: str, model: type[M]) -> list[M]:
    cur = con.execute(sql)
    columns = [d[0] for d in cur.description or []]
    return [model.model_validate(dict(zip(columns, r, strict=True))) for r in cur.fetchall()]


def published_routes(cfg: Config) -> dict[str, RouteFile]:
    """The committed showcase route files of this run, by route id."""
    routes_dir = cfg.path(cfg.showcase.output_dir) / "routes"
    return {
        p.stem: RouteFile.model_validate_json(p.read_bytes())
        for p in sorted(routes_dir.glob("*.json"))
    }


def _batch_documents(
    con: duckdb.DuckDBPyConnection,
    cfg: Config,
    hubs: Sequence[str],
    origins: Sequence[str],
    shared: _Shared,
) -> tuple[list[RouteDoc], int, list[OtherDays]]:
    """Every route document for routes from ``origins``; also the batch's daily rows, and the
    days no document holds (specs/011 FR-009)."""
    listed = ", ".join(f"'{o}'" for o in origins)
    pairs = [
        (str(o), str(d))
        for o, d in con.execute(
            f"SELECT DISTINCT origin, dest FROM itineraries WHERE origin IN ({listed}) "
            "ORDER BY origin, dest"
        ).fetchall()
    ]
    if not pairs:
        return [], 0, []
    period = cfg.period.dates()
    build_itineraries(
        con,
        "slots",
        hubs,
        cfg.itineraries,
        "_b_it",
        flights="flights",
        sold="sold_routings",
        period=period,
        od_pairs=pairs,
    )
    differing = con.execute(
        f"SELECT count(*) FROM ((SELECT * FROM _b_it EXCEPT ALL SELECT * FROM itineraries "
        f"WHERE origin IN ({listed})) UNION ALL (SELECT * FROM itineraries WHERE origin IN "
        f"({listed}) EXCEPT ALL SELECT * FROM _b_it))"
    ).fetchone()
    if differing and differing[0]:
        raise ServeError(f"rebuilt itineraries of origins {list(origins)} differ in {differing[0]}")
    daily_slack(con, "flights", "_b_it_days", "_b_slack", reuse_instances=True)
    classify(con, "_b_slack", cfg.feasibility.boarding_cutoff_min, "_b_cls")
    itinerary_results(
        con,
        "_b_cls",
        shared.scenario,
        cfg.feasibility.min_sample_days,
        period,
        "_b_res",
        "_b_it",
    )
    con.execute(
        "CREATE OR REPLACE TABLE _b_days AS SELECT itinerary_id, service_date, match_status, "
        "CASE WHEN match_status_ok THEN CAST((epoch(out_dep) - epoch(in_arr)) // 60 AS INTEGER) "
        "END AS sched_layover_min FROM _b_it_days"
    )
    its = _rows(con, "SELECT * FROM _b_it ORDER BY itinerary_id", Itinerary)
    results = {r.itinerary_id: r for r in _rows(con, "SELECT * FROM _b_res", ItineraryResult)}
    daily: dict[str, list[DailyOutcome]] = {}
    for r in _rows(
        con,
        "SELECT itinerary_id, service_date, raw_slack_min, outcome FROM _b_cls "
        "WHERE status = 'paired' ORDER BY itinerary_id, service_date",
        DailyOutcome,
    ):
        daily.setdefault(r.itinerary_id, []).append(r)
    matched: dict[str, list[ItineraryDay]] = {}
    for d in _rows(con, "SELECT * FROM _b_days ORDER BY itinerary_id, service_date", ItineraryDay):
        matched.setdefault(d.itinerary_id, []).append(d)
    slot_ids = sorted({s for i in its for s in (i.inbound_slot, i.outbound_slot)})
    con.execute("CREATE OR REPLACE TEMP TABLE _b_slots (slot_id VARCHAR PRIMARY KEY)")
    con.executemany("INSERT INTO _b_slots VALUES (?)", [[s] for s in slot_ids])
    slot_days: dict[str, list[tuple[Any, int]]] = {}
    for sid, day, minute in con.execute(
        "SELECT d.slot_id, d.service_date, d.dep_local_min FROM slots_days d "
        "JOIN _b_slots USING (slot_id) ORDER BY d.slot_id, d.service_date"
    ).fetchall():
        slot_days.setdefault(str(sid), []).append((day, int(minute)))
    joins: dict[str, list[tuple[Any, int, int]]] = {}
    for sid, day, a, b in con.execute(
        "SELECT c.slot_id, c.change_date, c.from_local_min, c.to_local_min FROM slots_changes c "
        "JOIN _b_slots USING (slot_id) ORDER BY c.slot_id, c.change_date"
    ).fetchall():
        joins.setdefault(str(sid), []).append((day, int(a), int(b)))
    slots = {
        s.slot_id: SlotData(
            slot=s, days=slot_days.get(s.slot_id, []), joins=joins.get(s.slot_id, [])
        )
        for s in _rows(con, "SELECT s.* FROM slots s JOIN _b_slots USING (slot_id)", ScheduleSlot)
    }
    data = {
        i.itinerary_id: ItineraryData(
            itinerary=i,
            result=results[i.itinerary_id],
            daily=daily.get(i.itinerary_id, []),
            days=matched.get(i.itinerary_id, []),
        )
        for i in its
    }
    insights = build_insights(data, slots, shared.notes, cfg).itineraries
    inputs = assemble.Inputs(
        routes=[],
        comparisons=[],
        landing_comparison_id=None,
        landing_reason="",
        itineraries={i.itinerary_id: i for i in its},
        results=results,
        pairs={},
        missing_settings={},
        nonstop=shared.nonstop,
        slot_times=shared.slot_times,
        hub_times=assemble.hub_times(con, "_b_it", "_b_days", "slots_days", "flights"),
        insights=insights,
        hubs=hubs,
        sold_same_airline={},
        tight=frozenset(_tight(con, cfg, its, "_b_days")),
        daily=daily,
        notes=shared.notes,
        curation=shared.curation,
    )
    by_route: dict[str, list[Itinerary]] = {}
    for i in its:
        by_route.setdefault(f"{i.origin}-{i.dest}", []).append(i)
    period_model = assemble.data_period(cfg)
    docs: list[RouteDoc] = []
    for route_id, members in sorted(by_route.items()):
        origin, dest = route_id.split("-")
        showcase = shared.published.get(route_id)
        route = RouteFile(
            route_id=route_id,
            period=period_model,
            itineraries=[assemble.showcase_itinerary(i, inputs, cfg) for i in members],
            comparisons=list(showcase.comparisons) if showcase else [],
            disruption_notes=notes_for_route(
                shared.notes,
                origin,
                {i.hub for i in members},
                dest,
                {a for i in members for a in (i.airline_in, i.airline_out)},
            ),
        )
        if showcase is not None:
            check_showcase_route(route, showcase)
        docs.append(
            route_doc(route, shared.airports, shared.version, showcase=showcase is not None)
        )
    rows = sum(len(v) for v in daily.values())
    others = other_days_of(con, "_b_slack", "_b_days", period[0])
    for table in (
        "_b_it",
        "_b_it_days",
        "_b_it_exclusions",
        "_b_slack",
        "_b_cls",
        "_b_res",
        "_b_days",
    ):
        con.execute(f"DROP TABLE IF EXISTS {table}")
    return docs, rows, others


def other_days_of(
    con: duckdb.DuckDBPyConnection, slack: str, days: str, start: dt.date
) -> list[OtherDays]:
    """Each itinerary's days that no document holds (specs/011 FR-009), as offsets from
    ``start``: scheduled to connect but not counted, and reaching outside the data. Days on
    which the flights were not scheduled to connect are in neither list."""
    offset = f"date_diff('day', DATE '{start}', s.service_date)"
    return cast(
        "list[OtherDays]",
        con.execute(
            f"SELECT itinerary_id, coalesce(list({offset} ORDER BY s.service_date) "
            "FILTER (WHERE s.status = 'quality'), []), "
            f"coalesce(list({offset} ORDER BY s.service_date) "
            "FILTER (WHERE s.status = 'end_of_period'), []) "
            f"FROM {slack} s JOIN {days} d USING (itinerary_id, service_date) "
            "WHERE s.status = 'end_of_period' "
            "OR (s.status = 'quality' AND d.match_status = 'connects') "
            "GROUP BY itinerary_id ORDER BY itinerary_id"
        ).fetchall(),
    )


def check_showcase_route(route: RouteFile, published: RouteFile) -> None:
    """FR-004 (``showcase_problems``); the stage fails on the first problem."""
    problems = showcase_problems(route, published)
    if problems:
        raise ServeError(problems[0])


class _Shared:
    """Inputs every batch reads, loaded once."""

    def __init__(
        self,
        cfg: Config,
        con: duckdb.DuckDBPyConnection,
        version: DataVersion,
        airports: Mapping[str, AirportInfo],
    ) -> None:
        self.version = version
        self.airports = airports
        self.scenario = scenario_id(*_defaults(cfg))
        self.notes = load_disruption_notes(cfg.path(cfg.notes.disruption_file), cfg.period.dates())
        self.nonstop = {
            (n.origin, n.dest): n
            for n in read_models(con, derived(cfg, "nonstop.parquet"), NonstopMedian)
        }
        self.slot_times = assemble.slot_times(con, "slots_days", "flights")
        self.curation = CurationMeta.model_validate(read_json(derived(cfg, "curation.json")))
        self.published = published_routes(cfg)


def add_two_stop(con: duckdb.DuckDBPyConnection, cfg: Config, path: Path, progress: Any) -> str:
    """Trips with two stops (specs/010), into the finished database ``path``. ``con`` holds
    ``flights``, ``slots`` and ``slots_days``. The sold routings are read from the ticket
    sample once and kept beside the other derived tables."""
    sold = derived(cfg, two_stop.SOLD_FILE)
    if not sold.exists():
        raw = cfg.path(cfg.paths.raw_dir) / "db1b"
        zips = [
            (quarter_key(y, q), raw / f"{quarter_key(y, q)}.zip")
            for y, q in cfg.sources.db1b.quarter_list()
        ]
        missing = [str(p) for _, p in zips if not p.exists()]
        if missing:
            raise ServeError(f"raw DB1B file(s) missing: {', '.join(missing)}")
        if progress is not None:
            progress("two-stop trips: sold routings from the ticket sample")
        load_sold_two_stop(
            con,
            extracted_csvs(zips, derived(cfg, "db1b_extract")),
            cfg.itineraries.carrier_map,
            1,  # the minimum applies when trips are built, so a change of it takes effect
            "sold_two_stop",
        )
        write_table(con, "sold_two_stop", sold, SoldTwoStop, list(SoldTwoStop.model_fields))
    read_table(con, sold, "sold_two_stop")
    params = two_stop.parameters_for(cfg)
    trips = two_stop.build_trips(
        con,
        flights="flights",
        slots="slots",
        sold="sold_two_stop",
        rules=cfg.itineraries,
        params=params,
        period=assemble.data_period(cfg),
    )
    codes = {c for t in trips for leg in t.trip.legs for c in (leg.origin, leg.dest)}
    counts = two_stop.add_to_database(
        path, con, trips, params, airport_infos(codes, cfg.airports.overrides)
    )
    return f"two-stop trips: {counts}"


def stage_serve(
    con: duckdb.DuckDBPyConnection,
    cfg: Config,
    config_path: Path,
    *,
    database: Path | None = None,
    progress: Any = None,
) -> str:
    """Write the API database (``<derived_dir>/api/travelcheck.duckdb`` by default) and
    ``serve_manifest.json``. Returns a one-line summary."""
    started = time.perf_counter()
    version = data_version(cfg, config_path)
    load_flights(con, cfg)
    load_slots(con, cfg)
    read_table(con, derived(cfg, "itineraries.parquet"), "itineraries")
    hubs = read_json(derived(cfg, "hub_selection.json"), HubSelectionMeta)["connecting"]
    flight_instances(con, "flights")
    codes = {
        str(c)
        for row in con.execute("SELECT DISTINCT origin, hub, dest FROM itineraries").fetchall()
        for c in row
    }
    airports = {a.code: a for a in airport_infos(codes, cfg.airports.overrides)}
    shared = _Shared(cfg, con, version, airports)
    origins = [str(o) for (o,) in con.execute("SELECT DISTINCT origin FROM itineraries").fetchall()]
    batches = plan_batches(origins, cfg.serve.batch_origins)
    path = database or derived(cfg, DATABASE_NAME)
    writer = DatabaseWriter(path)
    peak_rows = 0
    days = 0
    itineraries = 0
    try:
        for n, batch in enumerate(batches, 1):
            docs, rows, others = _batch_documents(con, cfg, hubs, batch, shared)
            writer.add(docs)
            writer.add_other_days(others)
            peak_rows = max(peak_rows, rows)
            days += rows
            itineraries += sum(d.itinerary_count for d in docs)
            if progress is not None:
                progress(
                    f"serve: batch {n}/{len(batches)} ({', '.join(batch)}): {len(docs)} routes"
                )
        measurements = {
            "itineraries": itineraries,
            "routes": writer.routes,
            "paired_days": days,
            "largest_route": writer.largest[1],
            "largest_route_bytes": writer.largest[0],
            "document_bytes": writer.document_bytes,
            "batches": len(batches),
            "batch_origins": cfg.serve.batch_origins,
            "peak_batch_paired_days": peak_rows,
            "showcase_routes": sorted(shared.published),
        }
        meta = ServeMeta(
            schema_version=SCHEMA_VERSION,
            data_version=version,
            built_at=utc_now(),
            period=assemble.data_period(cfg),
            assumptions=assemble.assumptions(cfg),
            measurements={**measurements, "duration_s": round(time.perf_counter() - started, 1)},
        )
        used = sorted({c for c in codes if c in airports})
        writer.finish(meta, [airports[c] for c in used])
    except BaseException:
        writer.abort()
        raise
    # The search tables (specs/007 research R2), from the documents just written.
    serve_search.build(
        path,
        con,
        params=parameters_for(cfg),
        progress=progress,
    )
    add_two_stop(con, cfg, path, progress)
    digest = content_digest(path)
    size = path.stat().st_size
    if size > cfg.serve.max_database_mb * 1024 * 1024:
        raise ServeError(
            f"the API database is {size / 1024 / 1024:.0f} MB, above the "
            f"{cfg.serve.max_database_mb} MB limit ([serve] max_database_mb)"
        )
    # Every document, with the contract's sample and margin rules (about 90 s on the full
    # data; review round 5).
    problems = validate_database(path, None, validation_context(cfg), only=None)
    if problems:
        raise ServeError("; ".join(problems[:5]))
    missing = sorted(set(shared.published) - set(_route_ids(path)))
    if missing:
        raise ServeError(f"showcase routes missing from the API database: {missing}")
    inputs = {
        name: _sha256(derived(cfg, name)) for name in SERVE_INPUTS if derived(cfg, name).exists()
    }
    showcase_manifest = json.loads(
        (cfg.path(cfg.showcase.output_dir) / "manifest.json").read_text(encoding="utf-8")
    )
    manifest = {
        **json.loads(meta.model_dump_json()),
        "content_sha256": digest,
        "database_sha256": _sha256(path),
        "database_bytes": size,
        # What the database was built from (FR-003): the derived tables this stage read and
        # the pinned source files behind them.
        "inputs": inputs,
        "sources": showcase_manifest["sources"],
    }
    if database is None:  # `serve --check` builds a temporary copy: keep the real manifest
        write_json(derived(cfg, SERVE_MANIFEST), manifest)
    return (
        f"served {itineraries} itineraries on {writer.routes} routes; database "
        f"{size / 1024 / 1024:.1f} MB; largest route {writer.largest[1]} "
        f"({writer.largest[0] / 1024:.0f} KB); {meta.measurements['duration_s']} s"
    )


def _route_ids(path: Path) -> list[str]:
    con = duckdb.connect(str(path), read_only=True)
    try:
        return [str(r) for (r,) in con.execute("SELECT route_id FROM routes").fetchall()]
    finally:
        con.close()
