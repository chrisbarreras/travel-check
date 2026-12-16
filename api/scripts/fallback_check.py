"""SC-001 (specs/008-coverage-fallbacks): pairs of flight numbers that are both in the data
but form no covered itinerary get a reason and both flights' records.

    uv run python scripts/fallback_check.py <database> [--pairs N]

Half the pairs are random numbers; half are built to meet at an airport (the second flight
leaves from where the first one's usual leg arrives), so every reason is exercised. Pairs
that do form a covered itinerary are skipped. Prints the count of each reason; exits 1 on
any pair without a reason or a record.
"""

from __future__ import annotations

import random
import sys
from collections import Counter
from pathlib import Path

import duckdb

from travelcheck_api.lookup import lookup
from travelcheck_api.store import Store


def candidate_pairs(
    db: Path, n: int, seed: int = 0
) -> list[tuple[tuple[str, int], tuple[str, int]]]:
    con = duckdb.connect(str(db), read_only=True)
    try:
        legs = con.execute(
            "SELECT airline, number, origin, dest FROM flight_records ORDER BY ALL"
        ).fetchall()
    finally:
        con.close()
    rng = random.Random(seed)
    leaving: dict[str, list[tuple[str, int]]] = {}
    for a, num, o, _ in legs:
        leaving.setdefault(str(o), []).append((str(a), int(num)))
    numbers = sorted({(str(a), int(num)) for a, num, _, _ in legs})
    pairs: list[tuple[tuple[str, int], tuple[str, int]]] = []
    while len(pairs) < n // 2:
        x, y = rng.sample(numbers, 2)
        pairs.append((x, y))
    while len(pairs) < n:
        a, num, _, d = rng.choice(legs)
        onward = leaving.get(str(d))
        if onward:
            second = rng.choice(onward)
            if second != (str(a), int(num)):
                pairs.append(((str(a), int(num)), second))
    return pairs


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: fallback_check.py <database> [--pairs N]", file=sys.stderr)
        return 2
    db = Path(argv[0])
    n = int(argv[argv.index("--pairs") + 1]) if "--pairs" in argv else 1000
    pairs = candidate_pairs(db, n)  # read before the store opens the file its own way
    store = Store.open(db)
    reasons: Counter[str] = Counter()
    skipped: Counter[str] = Counter()
    failures: list[str] = []
    try:
        for k, (first, second) in enumerate(pairs):
            got = lookup(store, [first, second], None)
            name = f"{first[0]}{first[1]},{second[0]}{second[1]}"
            built_to_meet = k >= n // 2
            if got.outcome != "no_covered_connection":
                skipped[got.outcome] += 1
                continue
            if got.not_covered is None:
                failures.append(f"{name}: no reason")
            elif any(not r.legs for r in got.records):
                failures.append(f"{name}: a record is missing")
            elif any(
                leg not in shown.legs
                for leg in (got.not_covered.first, got.not_covered.second)
                for shown in got.records
                if shown.flight.code() == leg.flight_number
            ):
                # review round 5: the page must show the records of the legs it compares
                failures.append(f"{name}: a compared leg is missing from the records")
            elif built_to_meet and got.not_covered.reason == "no_meeting_airport":
                # review round 2: a leg of the first arrives where a leg of the second leaves
                failures.append(f"{name}: built to meet, but reported as not meeting")
            else:
                reasons[got.not_covered.reason] += 1
    finally:
        store.close()
    print(f"pairs checked: {sum(reasons.values()) + len(failures)}")
    for outcome, count in sorted(skipped.items()):
        print(f"  skipped, {outcome}: {count}")
    for reason, count in sorted(reasons.items()):
        print(f"  {reason}: {count}")
    for f in failures[:10]:
        print(f"  FAILED {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
