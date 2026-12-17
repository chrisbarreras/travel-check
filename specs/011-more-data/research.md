# Research: More Data

Measured on 2026-12-16 on the development computer.

## R1 Which period

**Decision**: on-time data from 2025-11 to 2026-10 (D47).

A sample of 4,000 of the 420,384 sold connections scheduled on 2026-10-14 was checked against each candidate period. "Meets" uses slots of 30 minutes around today's times, so the shares are estimates.

| Period | Flight and leg seen on 30+ days | Meets on 60% of days | on 40% | on 30+ days |
|---|---|---|---|---|
| 2024-07 to 2025-06 | 34% | 25.5% | 38.9% | – |
| 2025-09 to 2026-08 | 49.9% | 28.1% | 47.3% | 85.5% |
| 2025-10 to 2026-09 | 57.4% | 29.6% | 49.6% | 87.9% |
| 2025-11 to 2026-10 | 66.4% | 32.6% | 55.8% | 93.5% |
| 2024-11 to 2026-10 | 67% | 26.3% | 47.2% | – |

**Not done**: lowering the 60% rule. It would cover more, but ADR-0013 chose it so that covered trips exist on most days. That is a separate decision with its own evidence.

## R2 Where each source ends

| Source | Published to | Used |
|---|---|---|
| On-time (monthly files) | 2026-10 | 2025-11 to 2026-10 |
| DB1B Market (quarterly files) | 2025-Q2 (2025-3 answers 404) | 2024-3 to 2025-2 |
| T-100 (manual download) | in hand to 2026-08 | 2025-09 to 2026-08 |

T-100 only ranks airports for the choice of examples, so the owner need not download it again.

## R3 Connecting airports

**Decision**: every airport with a routing of 30 or more sampled passengers (D49). The existing builder, run read-only on the present data:

| | 7 hubs | Any airport |
|---|---|---|
| Airports with covered trips | 7 | 102 (131 with a sold routing) |
| One-stop trips | 146,444 | 239,320 |
| Airport pairs | 24,297 | 29,691 |
| Build time of the trips | – | 3.8 min |

The largest: ATL 50,389, DFW 43,760, CLT 35,939, DEN 23,632, ORD 22,976, IAH 14,200, DTW 6,084, MSP 5,583, SEA 5,488, SLC 5,413.

**Size**: the database holds 247.5 MB for 146,444 trips, so about 400 MB is expected, below the 1 GB limit. `serve` took 92 minutes and should take about 2.5 hours.

## R4 What the selected hubs still do

The score over airlines, departures, passengers and weather stays, as the published description of the main hubs and to define a "regional" origin for the examples. It no longer limits which trips are built.

`hub_selection.json` gains `connecting`: all airports with a routing at the sold minimum. Every stage that builds trips reads that list. One list keeps the examples and the service on the same trips.

## R5 Parameters

The fallback parameters and the two-stop minimum move to `[search]` and `[two_stop]` in `config/phase1.toml` (D24, D37). `sold_two_stop.parquet` is written unfiltered by the minimum, which `build_candidates` already applies, so a changed minimum takes effect.

## R6 One day of a one-stop trip

The search rows hold the days that count (`day_mask`). Two more masks are added, as for two stops: scheduled but not counted, and outside the data. The answer takes the same four states as the two-stop answer.

## R7 Tests

The fixtures are synthetic and keep their own dates and configuration values (2024-07 to 2025-06), so hand-counted numbers stay valid. Tests that read the real examples (the landing example, screenshots of the examples, the offline copy) are updated after the rebuild.
