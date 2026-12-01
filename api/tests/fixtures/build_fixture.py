"""The API test database (specs/006 research R10).

Built with the pipeline's own writer from public data only:
- the 12 committed showcase routes. LIT-LGA's document lists one itinerary more than its
  file, as real showcase routes do: a file shows at most 12 of a route's itineraries, the
  API every one (FR-004's subset rule, review round 1);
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

from flight_pipeline.api_models import DataVersion
from flight_pipeline.serve import SCHEMA_VERSION, DatabaseWriter, ServeMeta, route_doc
from flight_pipeline.showcase.models import (
    DailySeries,
    FailureBreakdown,
    Rate,
    RouteFile,
    ShowcaseIndex,
    ShowcaseItinerary,
)

REPO = Path(__file__).resolve().parents[3]
SHOWCASE = REPO / "site-data" / "showcase"
FIXTURE = REPO / "api" / "data" / "travelcheck.duckdb"
SYNTHETIC_ROUTE = "LIT-BOS"
THIN_ITINERARY = "LIT-ATL-BOS:SYNTHETIC-THIN"
EXTENDED_SHOWCASE = "LIT-LGA"
EXTRA_ITINERARY = "LIT-ATL-LGA:SYNTHETIC-EXTRA"
MIN_SAMPLE = 30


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
    used = sorted({c for d in docs for c in (d.origin, d.dest, *d.hubs)})
    return writer.finish(meta, [airports[c] for c in used])


if __name__ == "__main__":
    print(build())
