# Validation: Trips with Two Stops

Run on 2026-12-16, after the fixes of review round 4.

| Check | Result |
|---|---|
| Pipeline tests | The whole suite passed in the pull request's CI on 49dc0e7 (round 4), the last change of code |
| API tests | 234 passed; pyright clean |
| Unit and component tests (web) | 1,462 passed |
| Browser tests in the pinned container | 211 passed, with the new screenshot of three flights that are no covered trip |
| First view | Scripts 128 KB and data 22.5 KB compressed (budget 150 KB each); offline copy 674.5 KB (800) |
| Lighthouse | Limits: performance 0.90, accessibility 1.00. On 49dc0e7 it passed in one of two CI runs; in the other the landing page's median performance was 0.85 (runs of 0.71, 0.85 and 1.00). `main` failed the same way on 2026-12-15, before this feature. Merged only with a green run. On the development computer the medians fail on both this branch and `main`, because of a long task that Chrome does not attribute to any script |

## Success criteria

| Criterion | Evidence |
|---|---|
| SC-001: counts equal a recount | Fixture: hand-counted days. Full data: `serve-search --validate` recounts about 250 trips with separate code; no difference. The round 2 reviewer ran it with 2,000 |
| SC-002: counts add up, on every trip | Checked by the model for all 10,289 trips |
| SC-003: 95% within 100 ms | On the full data: three numbers 31.6 ms; three numbers that form no trip 88.7 ms, the slowest group |
| SC-004: hosting limits | Database 247.5 MB of 1 GB. The service's memory peaked at 283 MB of 512 after 1,600 requests on the full data |
| SC-005: accessibility and budgets | Axe and keyboard tests of the new states passed; sizes above |

## The data

10,289 trips on 2,388 airport pairs, 1,050 of them without a one-stop itinerary. The share of days on which the whole trip worked ranges from 9.5% to 99.6%, with a median of 84.9%. Every trip has at least 219 counted days, so none shows "insufficient data" today.

## Tried on the full data

On the built page with the full database: a low rate, flights in another order with a date, a future date, an overnight connection, three flights of different trips, an unknown number, a pair that only two-stop trips serve, one number flying twice, and a trip from Guam on the first day of the data.

## Fixture times

The fixture's clock times are UTC everywhere, so a screenshot shows 12 hours between 8:00 am in Little Rock and 8:00 pm in Anchorage. Real trips use each airport's time zone: ABQ to ANC gives 589 minutes, which matches its local times.

## Live check (2026-12-16)

Merged as 7095790 (PR #25) with every check green; `api-deploy` and `web-deploy` passed. On the live service the three two-stop endpoints answered in 0.18 to 0.31 s. On the live page at 360 px, without browser errors:

- AA1845, AA1911, AA4991 on 2025-01-10, a day with a cancelled flight: 18% of 221 days, and "were scheduled to connect on Fri, Jan 10, 2025. Whether they did that day is not shown here."
- UA708, UA708, UA564, one number flying twice: ORD to LAX, 90% of 364 days.
