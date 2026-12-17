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

**A repeated number** (D44) is kept in a list or link of exactly three flights, and in a list of four whose halves each have two different numbers, because one number can fly twice in a booking. A name with its code, "Delta 988 (DL988)", is one mention. In a longer text each number is taken once.

The date read is the first flights' date. The offered flights are looked up without it, and their buttons say "(any date)" (D43). The same holds for the second connection of an uncovered trip.

## The trip card

A list item, not a button: it does not open the explorer.

1. Title: "LIT to ANC: Delta via ATL and SEA".
2. "the whole trip worked on 98% of 363 days, Jul 2024 – Jun 2025", or "insufficient data (25 days, …)".
3. With a date: the same month's history, or whether the flights were scheduled to connect that day (never how the day went: the text says that this is not shown, D46), or why that is not known, and whether they had these numbers.
4. Usual times, with "+1 day" for an arrival on a later date, total time, both layovers, flight numbers.
5. "Connections and months", closed at first: for each connection the scheduled and the needed time, the days it failed and its own share; cancellations and diversions; days not counted; and a table by month. A month without counted days says "no days counted". Below 30 days, no outcome: only the days not counted, and the table with each month's number of days.

After the cards: what "the whole trip worked" means, with a link to the methodology, then each flight's own record.

## States

| State | What is shown |
|---|---|
| Found, other order | "These flights are flown in another order: …" |
| Not on the date | An alert, then the result over the whole period. The alert says that the flights were not scheduled to connect as a trip that day only when a match has `numbers_on_date`; otherwise, that the numbers were not all on a covered trip's flights, so it is not known |
| No covered trip | An alert with the usual reasons, that the two connections' rates do not give the trip's, both connections as buttons, the records. No rate of a trip or connection |
| Number not in the data | The existing message for that number, both connections as buttons, the records |
| Waking | The existing message |
| Service unavailable or offline | That trips with two stops need it, Retry, both connections as buttons (the examples may have them) |

## Browse

- From and To offer every airport with one-stop or two-stop trips. Below From: how many arrivals have a one-stop itinerary, and how many more only a trip with two stops.
- The two-stop list has its own heading and count, after the one-stop list or its "not covered" message. When a one-stop list is shown, a line says that its filters do not narrow the two-stop list.
- If the airports of two-stop trips cannot be loaded, one-stop browsing works, with a message and Retry.
- A pair without two-stop trips shows nothing new. If the list cannot be loaded: a message and Retry.
