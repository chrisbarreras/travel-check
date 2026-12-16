# Validation: Trips with Two Stops

Run on 2026-12-16, after the fixes of review round 1.

| Check | Result |
|---|---|
| Pipeline tests | 736 passed on the code before round 1. After its fixes: the unit tests of the changed modules and the `serve-search` integration tests passed; CI runs the whole suite |
| API tests | 234 passed; pyright clean |
| Unit and component tests (web) | 1,454 passed |
| Browser tests in the pinned container | 208 of 210 passed. The other two expected a sentence that round 1 changed; updated, they pass |
| First view | Scripts 128 KB and data 22.5 KB compressed (budget 150 KB each); offline copy 674.5 KB (800) |
| Lighthouse | Decided by the pull request's CI run. On the development computer the medians fail on both this branch and `main`, because of a long task that Chrome does not attribute to any script |

## Success criteria

| Criterion | Evidence |
|---|---|
| SC-001: counts equal a recount | Fixture: hand-counted days. Full data: `serve-search --validate` recounts about 250 trips with separate code; no difference. The round 1 reviewer ran it with 500 |
| SC-002: counts add up, on every trip | Checked by the model for all 10,289 trips |
| SC-003: 95% within 100 ms | On the full data: three numbers 31.6 ms; three numbers that form no trip 88.7 ms, the slowest group |
| SC-004: hosting limits | Database 247.5 MB of 1 GB. The service's memory peaked at 283 MB of 512 after 1,600 requests on the full data |
| SC-005: accessibility and budgets | Axe and keyboard tests of the new states passed; sizes above |

## The data

10,289 trips on 2,388 airport pairs, 1,050 of them without a one-stop itinerary. The share of days on which the whole trip worked ranges from 9.5% to 99.6%, with a median of 84.9%. Every trip has at least 219 counted days, so none shows "insufficient data" today.

## Tried on the full data

On the built page with the full database: a low rate, flights in another order with a date, a future date, an overnight connection, three flights of different trips, an unknown number, and a pair that only two-stop trips serve.

## Fixture times

The fixture's clock times are UTC everywhere, so a screenshot shows 12 hours between 8:00 am in Little Rock and 8:00 pm in Anchorage. Real trips use each airport's time zone: ABQ to ANC gives 589 minutes, which matches its local times.
