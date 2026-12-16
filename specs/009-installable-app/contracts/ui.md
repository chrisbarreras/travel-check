# Contract: what the page shows

| State | Text |
|---|---|
| Offline, copy saved | "You are offline. The example routes work from the copy saved on this device. Search across all routes and the map’s background need a connection." |
| Offline, no copy | "You are offline. Search and other routes need a connection." |
| Lookup, offline | "Searching all routes needs a connection. Searching the example routes only." + Retry + the example results |
| Lookup over the examples, when some example routes could not be loaded | No match: "… could not be checked: not every example route could be loaded." With matches: "Not every example route could be loaded, so there may be more matches." Both with Retry. Never "is not on one of the example routes" |
| Browse, offline | "Searching all routes needs a connection, so only the example routes are offered." + Retry |
| Browse, a pair outside the examples, when the connection dropped after the airports loaded | "These itineraries need a connection." + Retry |
| A route outside the examples, offline | Heading "This route needs a connection"; "You were offline when it was requested. Nothing is shown without its data."; Retry; Back to the example |
| An example route, offline | After the number of itineraries: "These are the saved ones; with a connection, the route may have more." |
| Browser offers installation | Footer button "Install the app" |

- The notice is in a live region (`role="status"`) that is always on the page, below the header text.
- "Waking the data service…" is never shown when the browser reports that it is offline, also when the connection drops while waiting.
- After a share: the tab "By flight numbers" is selected, the text is in the box, the lookup has run, and the address is `/check/?flights=…` as after a paste. When no flight number was found, the address is the site's base.
