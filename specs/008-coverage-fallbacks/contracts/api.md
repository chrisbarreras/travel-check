# Contract: Coverage fallbacks (extends specs/007 contracts/api.md)

**Models**: [../data-model.md](../data-model.md)

Everything in features 006 and 007 still applies:
- the version header;
- gzip;
- ETag with 304;
- CORS;
- the "other" request limit.

## `GET /v1/lookup` (extended)

| Case | New fields |
|---|---|
| Any lookup | `records`: one entry per asked flight, with its legs (up to 10) and `total_legs`. Empty `legs` for a number not in the data |
| `no_covered_connection` with two numbers | `not_covered` with its reason and facts. When the reason is `not_sold_or_rare`, `hub_pool` is set (rate, or `too_few`). `alternatives` lists up to 5 covered itineraries from the first flight's origin to the second flight's destination; `alternatives_total` is the full count |
| Matches with insufficient data | `small_sample` from the floor |

## `GET /v1/routes/{route_id}/small-samples`

**200** `SmallSamples`.
- It has the same route errors as the route document: 400, 404 `not_covered`, 404 `reverse_covered`.
- It counts against the "other" limit, not the route-document limit.

## `GET /v1/coverage/{origin}-{dest}`

**200** `PairCoverage` for any two well-formed, different airport codes, whether or not they are covered.

**400** for a malformed pair.

## Tests (api/tests)

- **`test_fallbacks.py`:**
  - each reason on the fixture;
  - records against a recount;
  - the hub pool at, and just below, the minimum;
  - alternatives and their total;
  - a small sample at 4, 5, 29 and 30 days.
- **`test_coverage.py`:** a covered pair, a reverse-only pair, a pair with neither, and a malformed one.
- **`test_contract.py`:** the new responses.
