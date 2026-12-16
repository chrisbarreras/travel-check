# ADR-0010: The current selection lives in the URL

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

The map, itinerary list and timeline must always show the same selection. Keeping three copies of that state in sync is error-prone. A portfolio demo also benefits from links that open directly on a specific, striking example.

## Decision

- The **URL query string is the single source of truth** for the current selection, for example `?route=RDM-BOS&itinerary=2`, plus adjustable settings such as transfer time.
- The map, list and timeline all read the selection from the URL and update it on user interaction.
- Invalid or outdated parameters fall back to a sensible default view, never to an error page.

## Consequences

- The three views can't disagree, because they share one source.
- Any view can be shared or bookmarked, and the README and resume can link straight to a showcase example.
- The browser's back and forward buttons move through selections, which must be checked so it doesn't feel jumpy (for example, by replacing history entries for slider changes rather than adding them).
- Parameter names become a small public interface and should stay stable once links are shared.

## Addendum (2026-12-15, specs/007-route-search): the `/check` address

A second public address form joins `?route=…&itinerary=…`: `/check?flights=DL988,DL1497&date=2025-03-14` (`date` optional) runs a flight-number lookup. It is a public interface like the selection parameters: links in emails and on other sites depend on it, so its parameters change only with a new ADR.

- `flights`: one or two flight numbers in travel order, comma-separated, as an airline code and number (leading zeros and case ignored). Three or more use the first two.
- `date`: an ISO date, the departure date of the first flight.
- An unreadable value is named on the page, beside the search, never an error page.
- The build writes `check/index.html` (a copy of the app shell) so the address works on a static host without a single-page fallback (decision D10). Once the visitor opens a result, the address returns to the site's own path with the `route` and `itinerary` parameters.
