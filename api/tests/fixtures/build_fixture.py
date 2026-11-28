"""The API test database (specs/006-risk-api research R10).

Built with the pipeline's own writer from public data only: the 12 committed showcase
routes, plus one synthetic non-showcase route, LIT-BOS. LIT-BOS has an itinerary with
enough days and one with too few ("insufficient data"). The 12 showcase routes also give
reverse-direction cases: for example LAX-LGA, which is not covered, while LGA-LAX is.

Run ``uv run python -m tests.fixtures.build_fixture`` from ``api/`` to rewrite it.
"""

from __future__ import annotations

import json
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
FIXTURE = Path(__file__).resolve().parent / "travelcheck.duckdb"
SYNTHETIC_ROUTE = "LIT-BOS"
THIN_ITINERARY = "LIT-ATL-BOS:SYNTHETIC-THIN"


def version() -> DataVersion:
    m = json.loads((SHOWCASE / "manifest.json").read_text(encoding="utf-8"))
    return DataVersion(
        code_version=m["code_version"],
        config_sha256=m["config_sha256"],
        notes_sha256=m["notes_sha256"],
    )


def showcase_routes() -> list[RouteFile]:
    return [
        RouteFile.model_validate_json(p.read_bytes())
        for p in sorted((SHOWCASE / "routes").glob("*.json"))
    ]


def _thin(base: ShowcaseItinerary) -> ShowcaseItinerary:
    """Ten paired days: below the 30-day minimum, so counts and no rate."""
    days = 10
    return base.model_copy(
        update={
            "itinerary_id": THIN_ITINERARY,
            "result": Rate(
                status="insufficient_data",
                rate=None,
                paired_days=days,
                count_feasible=8,
                definition="connection_feasibility",
            ),
            "failures": FailureBreakdown(
                too_little_time=2, cancelled=0, diverted=0, dominant="too_little_time"
            ),
            "daily": DailySeries(
                day_offset=list(range(days)),
                slack_min=list[int | None]([60] * 8 + [5, 5]),
                outcome="F" * 8 + "T" * 2,
            ),
            "monthly": [],
            "faster_alternatives": [],
            "connecting_options": [],
        }
    )


def synthetic_route(lit_lga: RouteFile) -> RouteFile:
    """LIT-BOS: one real LIT-LGA itinerary through ATL (renamed), and a thin one."""
    first = next(i for i in lit_lga.itineraries if i.hub == "ATL")
    ok = first.model_copy(
        update={
            "itinerary_id": "LIT-ATL-BOS:SYNTHETIC-OK",
            "faster_alternatives": [],
            "connecting_options": [],
        }
    )
    used = {n for m in ok.monthly for n in m.note_ids}
    return RouteFile(
        route_id=SYNTHETIC_ROUTE,
        period=lit_lga.period,
        itineraries=[ok, _thin(first)],
        comparisons=[],
        disruption_notes=[n for n in lit_lga.disruption_notes if n.note_id in used],
    )


def build(path: Path = FIXTURE) -> str:
    """Write the fixture database; returns its content digest."""
    index = ShowcaseIndex.model_validate_json((SHOWCASE / "index.json").read_bytes())
    airports = {a.code: a for a in index.airports}
    routes = showcase_routes()
    synthetic = synthetic_route(next(r for r in routes if r.route_id == "LIT-LGA"))
    docs = [route_doc(r, airports, version(), showcase=True) for r in routes]
    docs.append(route_doc(synthetic, airports, version(), showcase=False))
    writer = DatabaseWriter(path)
    writer.add(docs)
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
