# UI Contract: Trips with Two Stops

All in "Find a trip". Words follow the existing style: what happened, over which days.

## Reading flight numbers

| Numbers found | Looked up | Offered |
|---|---|---|
| 1 or 2 | All, as before | – |
| 3 | All three, as one trip | – |
| 4 | The first two | The other two together, as the way back (D42) |
| 5 or 6 | The first three | The others together |
| 7 or more | The first three | Each of the others on its own |

## The trip card

A list item, not a button: it does not open the explorer.

1. Title: "LIT to ANC: Delta via ATL and SEA".
2. "the whole trip worked on 98% of 363 days, Jul 2024 – Jun 2025", or "insufficient data (25 days, …)".
3. With a date: the same month's history, or whether the flights connected that day, and whether they had these numbers.
4. Usual times, total time, both layovers, flight numbers.
5. "Connections and months", closed at first: the days each connection failed, each connection alone, cancellations and diversions, days not counted, and a table by month.

After the cards: what "the whole trip worked" means, with a link to the methodology, then each flight's own record.

## States

| State | What is shown |
|---|---|
| Found, other order | "These flights are flown in another order: …" |
| Not on the date | An alert, then the result over the whole period |
| No covered trip | An alert with the usual reasons, that the two connections' rates do not give the trip's, both connections as buttons, the records. No rate of a trip or connection |
| Number not in the data | The existing message for that number, both connections as buttons, the records |
| Waking | The existing message |
| Service unavailable or offline | That trips with two stops need it, Retry, both connections as buttons (the examples may have them) |

## Browse

- From and To offer every airport with one-stop or two-stop trips. Below From: how many arrivals have a one-stop itinerary, and how many more only a trip with two stops.
- The two-stop list has its own heading and count, after the one-stop list or its "not covered" message. When a one-stop list is shown, a line says that its filters do not narrow the two-stop list.
- A pair without two-stop trips shows nothing new. If the list cannot be loaded: a message and Retry.
