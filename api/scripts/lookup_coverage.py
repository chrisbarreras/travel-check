"""SC-002 (specs/007-route-search): every covered itinerary is found by a lookup of its most
common flight numbers.

    uv run python scripts/lookup_coverage.py <database> [--sample N]

For each itinerary, the number its inbound slot carried on the most days and the number its
outbound slot carried on the most days are looked up with the API's own lookup, without a
date, with the lookup's own matching (``_pair``) and its full match list, before the 50-row
cap of a response (review round 1). The itinerary must be among them. Prints the count and
the first failures; exits 1 on any failure.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

import duckdb

from travelcheck_api.lookup import _pair  # pyright: ignore[reportPrivateUsage]
from travelcheck_api.store import Store


def most_common(db: Path) -> list[tuple[str, tuple[str, int], tuple[str, int]]]:
    con = duckdb.connect(str(db), read_only=True)
    try:
        rows = con.execute(
            """
            WITH ranked AS (
                SELECT slot_id, airline, number,
                       row_number() OVER (
                           PARTITION BY slot_id ORDER BY share DESC, airline, number
                       ) AS k
                FROM flight_slots
            ), best AS (SELECT slot_id, airline, number FROM ranked WHERE k = 1)
            SELECT s.itinerary_id, i.airline, i.number, o.airline, o.number
            FROM search_itineraries s
            JOIN best i ON i.slot_id = s.slot_in
            JOIN best o ON o.slot_id = s.slot_out
            ORDER BY s.itinerary_id
            """
        ).fetchall()
    finally:
        con.close()
    return [(str(r[0]), (str(r[1]), int(r[2])), (str(r[3]), int(r[4]))) for r in rows]


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: lookup_coverage.py <database> [--sample N]", file=sys.stderr)
        return 2
    db = Path(argv[0])
    cases = most_common(db)
    if "--sample" in argv:
        n = int(argv[argv.index("--sample") + 1])
        cases = random.Random(0).sample(cases, min(n, len(cases)))
    store = Store.open(db)
    failures: list[str] = []
    try:
        by_pair: dict[tuple[tuple[str, int], tuple[str, int]], set[str]] = {}
        for k, (_, a, b) in enumerate(cases, 1):
            if (a, b) not in by_pair:
                by_pair[(a, b)] = {c.row["itinerary_id"] for c in _pair(store, a, b, None)}
            if k % 10000 == 0:
                print(f"  {k}/{len(cases)} itineraries", file=sys.stderr, flush=True)
        for iid, a, b in cases:
            if iid not in by_pair[(a, b)]:
                failures.append(f"{iid}: {a[0]}{a[1]} then {b[0]}{b[1]} did not find it")
    finally:
        store.close()
    print(f"itineraries: {len(cases)}")
    print(f"found by their most common numbers: {len(cases) - len(failures)}")
    for f in failures[:10]:
        print(f"  {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
