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

`not_on_date` speaks for the covered itineraries only, never for the asked flights. A number can fly several legs in a day, so the flights may have connected elsewhere, even when `numbers_on_date` is true. A client must not say that they did not connect.

**Order, with a date.** Many pairs of numbers are covered in both orders, in different seasons. The order that answers best for the date is used; the asked order wins a tie:

1. a covered itinerary flew under the numbers that day, and was or may have been scheduled to connect;
2. a covered itinerary flew under the numbers that day;
3. a covered itinerary used them on any day.

The same ranking chooses the leg of a single number that has flown both flights of one itinerary, and the number named on an itinerary that uses either flight. Without a date, the larger share of days decides.

`swapped` (for three numbers, `travel_order`) says when it is not the asked order.

## Why two flights are not covered

`not_covered` of the same answer ([008's data model](../../008-coverage-fallbacks/data-model.md)) changes in two ways, because there is no list of analyzed hubs any more (FR-011):

| Before | Now |
|---|---|
| `reason`: `hub_not_analyzed` | `no_covered_connections_there`: the flights meet at an airport where no covered one-stop itinerary connects. Covered two-stop trips may, so a client must not say that no connection there is covered |
| `analyzed_hubs`: list | Removed |

## Database

The database schema is 1.4.0: the table `other_days` holds each trip's days in the states `not_counted` and `outside_data`.
