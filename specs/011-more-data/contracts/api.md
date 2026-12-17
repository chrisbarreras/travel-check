# Contract: API changes

Replaces the `connected_on_date` rows of [007's contract](../../007-route-search/contracts/api.md). Everything else there stands.

`GET /v1/lookup?flights=…&date=…`, with one or two flights and a date in the data period: each match has `on_date` (null without such a date).

| `on_date` | The trip on that day |
|---|---|
| `connected` | Was scheduled to connect, and is counted. Whether it worked is not said (FR-010) |
| `not_counted` | Was scheduled to connect, but a flight's recorded times are missing or inconsistent |
| `outside_data` | Part of it is outside the data period, so nothing is known |
| `not_connected` | Was not scheduled to connect |

These are the states of the two-stop lookup ([010's contract](../../010-multi-stop/contracts/api.md)).

`outcome` is `found` when at least one match is `connected`, `not_counted` or `outside_data` that day, and `not_on_date` when every match is `not_connected`.

`not_on_date` speaks for the covered itineraries, not always for the asked flights. When `numbers_on_date` is false for every match, the numbers were on other flights that day, or did not all fly, and may have connected there: a client must not say that they did not.

## Why two flights are not covered

`not_covered` of the same answer ([008's data model](../../008-coverage-fallbacks/data-model.md)) changes in two ways, because there is no list of analyzed hubs any more (FR-011):

| Before | Now |
|---|---|
| `reason`: `hub_not_analyzed` | `no_covered_connections_there`: the flights meet at an airport where no covered one-stop itinerary connects. Covered two-stop trips may, so a client must not say that no connection there is covered |
| `analyzed_hubs`: list | Removed |

## Database

The database schema is 1.4.0: the table `other_days` holds each trip's days in the states `not_counted` and `outside_data`.
