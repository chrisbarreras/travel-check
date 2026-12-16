# Research: Route Search

**Feature**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Measurements below come from the published database and the Phase 1 stage outputs in `data/derived/phase1/` (built 2026-12, data version of `api/data.lock.json`).

| Measure | Value |
|---|---|
| Covered routes (pairs) | 24,297, on 252 departure and 252 arrival airports (255 airports with hubs) |
| Covered itineraries | 146,444, using 6,033 schedule slots |
| Route document, uncompressed | median 23.8 KB, 95th percentile 96.9 KB, largest 373.5 KB (LAX-LGA) |
| Route document, gzip | 95th percentile 16.4 KB, largest 53.3 KB |
| Flight numbers in the data | 34,430 (airline and number), on 300,776 (number, slot) combinations |
| Itineraries using one number | up to 1,237 (AA3390: a number reused on many legs) |
| Marketing airlines | AA, AS, B6, DL, F9, G4, HA, NK, UA, WN. Regional operators (9E, C5, G7, MQ, OH, OO, PT, QX, YV, YX, ZW) fly under those codes |
| Days in the period | 365 (2024-07-01 to 2025-06-30) |

## R1. Browse reuses the route document

**Decision**: the browse list for a pair is built in the browser from the existing `GET /v1/routes/{route_id}` document. No new summary endpoint (decision D7).

**Rationale**: the document already holds every field a row needs: `result`, `hub`, `airline`, `airline_out`, `schedule` and `daily`. At the 95th percentile it is 16 KB compressed. Opening a result then needs no second request, since the explorer shows the same document. Its ETag and cache headers already exist, and so does the waking logic.

**Alternatives considered**: a summary endpoint per pair, about 10 times smaller. That means a second model, a second table and a second request when a row is opened, to save about 15 KB once per pair.

## R2. The search index is added to the published database

**Decision**: a new pipeline step, `serve-search`, adds the search tables to an existing API database. It reads the database's own route documents and the stage outputs `slots.parquet` and `slots_days.parquet`. It leaves `meta.data_version` and every route document unchanged. The schema version becomes 1.1.0, and the full `serve` stage runs the same step at its end (decision D8).

**Rationale**:
- The tables are indexes over numbers that already exist: no new statistic is computed.
- Keeping the data version means the static showcase manifest still matches (specs/006 FR-012), so no showcase republish and no 92-minute rebuild are needed.
- The step takes minutes, and `serve --check` still proves a full rebuild gives the same contents, since `content_digest` now includes the new tables.

**Alternatives considered**: a full `serve` rebuild. It changes `git_commit` in the data version, so it forces a showcase republish, and it recomputes 311,000 intervals to produce identical documents.

## R3. Flight-number index

**Decision**: the table `flight_slots(airline, number, slot_id, days, share, day_mask)` has one row per flight number and schedule slot that carried it.
- `day_mask` is a 365-bit set, one bit for each day of the period on which that slot flew under that number, as 46 bytes.
- `share` is `days / slots.scheduled_days`.
- Rows are inserted sorted by `(airline, number)`, so DuckDB's zone maps prune a lookup to one row group.

Only slots used by a covered itinerary are kept. A number that is in the data but on no covered slot is recorded by the table `flight_numbers(airline, number)`, which holds all 34,430 numbers, so the page can tell "not in the data" from "no covered connection" (FR-009).

**Rationale**: a lookup needs the slots a number used and, with a date, whether it used them that day. A mask answers both without the 7.7 million daily rows. Estimated size: about 15 MB.

**Alternatives considered**:
- Shipping `slots_days`: 7.7 million rows, about 60 MB.
- Only the slot's usual numbers (`slots.flight_numbers`): this cannot match "the day's actual number" (spec edge case).

## R4. Itinerary search rows

**Decision**: the table `search_itineraries` has one row per covered itinerary: route, slots, hub, airlines, local times, the full-period result, the 12 monthly results as compact arrays, and `paired_mask`.
- `paired_mask` is a 365-bit set of the itinerary's paired days, keyed by the inbound flight's service date: the document's `daily.day_offset`.
- The monthly arrays hold each month's key, status, paired days and rate.
- Each row is read from the itinerary's own route document, so every value equals what the explorer shows.

There are ART indexes on `slot_in` and `slot_out`.

**Confirmed (T001)**: `daily.day_offset` is built as `service_date − period start` over the itinerary's daily rows (`showcase/slider.py` `daily_series`), and those rows are keyed by the inbound flight's service date. A test on the synthetic year checks that every paired-mask day is a connecting day of `itinerary_days`.

**Rationale**: a lookup can then answer with each match's rate, sample and month history without decompressing route documents. A one-number lookup can match 1,237 itineraries, and decompressing those documents on 0.1 CPU would take seconds.

**Alternatives considered**:
- Decompressing route documents on request: too slow for one-number lookups.
- Storing each itinerary's monthly list as JSON: about 100 MB.

## R5. Lookup semantics

**Decision**:
- **Two numbers, in travel order.** The first must be carried by the itinerary's inbound slot and the second by its outbound slot.
- **Without a date,** a number matches if the slot carried it on any day. Each match states its share of days.
- **With a date in the period,** the date is the departure date of the first flight, the inbound service date (decision D12):
  - the first number must be on the inbound slot that day;
  - the second must be on the outbound slot that day or the next, since a connection can cross midnight;
  - the match then states whether the itinerary connected that day (`paired_mask`).
- **When nothing matches in the given order,** the reversed order is tried, and a hit is labelled as swapped.
- **One number** lists the itineraries that use it in either role. The list is ordered as browse is, shows at most 50 (`total` gives the full count), and asks for the second number or a date (decision D9).
- **With a date outside the period,** there is no day filter. Each match carries the same calendar month's result, labelled as history in the interface (FR-010).

**Rationale**: these follow the spec's clarifications. Trying the reversed order is cheap and covers a common paste mistake.

## R6. Parsing stays in the browser

**Decision**: the paste box parses text in the browser with a pure, unit-tested function, `parseTrip`. The API receives only normalized numbers (`DL988`) and an ISO date (decision D11). The API accepts at most two numbers. Three or more are handled by the page before any request is sent: it uses the first two and lists the rest.

**Rationale**:
- Pasted confirmation emails contain personal data, and the spec keeps it in the browser.
- A pure function is easy to test with the 10 or more text fixtures that SC-005 requires.
- The link `/check?flights=…` uses the same normalized form.

**Parsing rules**:
- **Flight numbers:** a code (two characters, letters or a digit plus a letter, from a known list) or a common airline name, optionally followed by "flight" or "#", then 1 to 4 digits with optional leading zeros.
- **Things that are not flight numbers:** a number glued to longer words is rejected, and so are confirmation codes, times ("10:45"), prices and years.
- **Dates:** ISO, US numeric (M/D/YYYY, with or without a leading zero), and English month names in "Mar 14, 2025", "14 March 2025" and "Friday, March 14, 2025" forms.
- **Ambiguous text:** an ambiguous two-digit year or a numeric date with the day first is not read, and the page says so.

**Known codes:** the 10 marketing airlines. The regional operators are also recognized, and the page says to use the marketing airline's number.

## R7. The `/check` address on GitHub Pages

**Decision**: the build writes `check/index.html`, a copy of the app shell, so `/travel-check/check?flights=…` loads the app (decision D10). GitHub Pages redirects `/check` to `/check/` and keeps the query string. The app routes on `location.pathname` ending in `/check` or `/check/`.

**Rationale**: GitHub Pages has no single-page fallback. A copied shell works on any static host and avoids a redirect flash.

**Alternatives considered**:
- The `404.html` redirect trick: the address shows a 404 first, which is bad for crawlers.
- A query parameter on the root, `?check=`: this is not the address the spec and roadmap define.

## R8. Airport list

**Decision**: `GET /v1/airports` returns the covered airports with name and city, each with its sorted list of covered arrival airports. It is built from the existing `airports` and `routes` tables when the API starts, and served with an ETag. The response is about 120 KB uncompressed and 25 KB compressed.

**Rationale**: the type-ahead needs city names, and the arrival choice is limited to covered pairs in that direction (FR-001). One cached request serves both. The `/v1/routes` list has no cities and is about 10 times larger.

## R9. Performance

**Decision**:
- **Endpoint limits:** lookup and airports use the existing "other" request limit (120 per minute, 3,000 per hour). Route documents keep theirs.
- **SC-004:** measured on the full database by `api/scripts/benchmark.py`, extended with lookups: 200 random two-number lookups of covered itineraries, 200 one-number lookups and 50 not-found lookups, single-threaded. The local target is a 95th percentile of at most 100 ms, as in specs/006 research R11, which leaves room for the free tier's 0.1 CPU.
- **Web bundle:** the search adds about 8 KB compressed, within feature 003's limits.

## R10. Showcase fallback

**Decision**: without the service, a showcase lookup runs in the browser over the 12 static route files. Their itineraries carry `find.legs` flight numbers and shares. Browse offers the showcase pairs only. The page says it is searching the example routes while the service is unavailable.

**Rationale**: FR-014 and SC-007. These files are already loaded or cached, and no new static index is needed (decision D6).

**Limitation**: the static files carry only the usual numbers (`find.legs`), not daily masks, so a date is not matched against a day here. The page says so.
