"""SC-002 (specs/007-route-search): every covered itinerary is found by a lookup of its most
common flight numbers.

    uv run python scripts/lookup_coverage.py <database> [--sample N]

For each itinerary, the number its inbound slot carried on the most days and the number its
outbound slot carried on the most days are looked up with the API's own lookup, without a
date. The itinerary must be among the matches (or counted, when one number is used by more
than the 50 shown). Prints the count and the first failures; exits 1 on any failure.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

import duckdb

from travelcheck_api.lookup import lookup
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
        for _, a, b in cases:
            by_pair.setdefault((a, b), set())
        for k, (a, b) in enumerate(by_pair, 1):
            got = lookup(store, [a, b], None)
            ids = {m.itinerary_id for m in got.matches}
            if got.total_matches > len(got.matches):  # more than shown: count, not list
                ids.add("*")
            by_pair[(a, b)] = ids
            if k % 10000 == 0:
                print(f"  {k}/{len(by_pair)} lookups", file=sys.stderr)
        for iid, a, b in cases:
            found = by_pair[(a, b)]
            if iid not in found and "*" not in found:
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
