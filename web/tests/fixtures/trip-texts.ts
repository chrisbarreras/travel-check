// Real-world text formats for the paste box (specs/007-route-search SC-005). Each is written in
// the layout of an airline confirmation, booking site or calendar entry, with no personal data:
// names, confirmation codes and ticket numbers are made up.

export interface TripText {
  name: string;
  text: string;
  flights: string[];
  date: string | null;
  extra?: string[];
}

export const TRIP_TEXTS: TripText[] = [
  {
    name: "airline confirmation email (Delta style)",
    text: `Your trip confirmation
Confirmation #: QXZ7PL
Friday, March 14, 2025
DELTA 988          DEPART LIT 6:00AM   ARRIVE ATL 8:20AM
DELTA 1497         DEPART ATL 9:30AM   ARRIVE LGA 11:58AM
Seat 23C · Main Cabin (V)`,
    flights: ["DL988", "DL1497"],
    date: "2025-03-14",
  },
  {
    name: "airline itinerary (United style)",
    text: `Flight 1 of 2 UA1201
Tue, Nov 05, 2024
08:15 IAH  Houston, TX, US (IAH)
11:52 SFO  San Francisco, CA, US (SFO)
Flight 2 of 2 UA 845
Tue, Nov 05, 2024`,
    flights: ["UA1201", "UA845"],
    date: "2024-11-05",
  },
  {
    name: "airline trip summary (American style)",
    text: `Record locator: ABCDEF
AA 2210 · Operated by Envoy Air as American Eagle
Depart MCO 2:05 PM · Arrive DFW 3:58 PM
AA 1388
Depart DFW 5:15 PM · Arrive LAS 6:20 PM
Date of travel: 1/23/2025`,
    flights: ["AA2210", "AA1388"],
    date: "2025-01-23",
  },
  {
    name: "low-cost carrier (Southwest style)",
    text: `Southwest Airlines # 1234
Sat, Feb 8, 2025 Departs 07:05 AM SMF
Flight # 0567  Change planes in LAS
Southwest 567 departs 10:40 AM`,
    flights: ["WN1234", "WN567"],
    date: "2025-02-08",
  },
  {
    name: "booking site summary (online travel agency style)",
    text: `Total $412.80 · 1 traveler
Wed, Apr 2 2025
Alaska Airlines 3402 · Economy
SEA → SFO · 1h 58m
Alaska Airlines 1189
SFO → BOS · 5h 32m`,
    flights: ["AS3402", "AS1189"],
    date: "2025-04-02",
  },
  {
    name: "search results copied from a flight search site",
    text: `6:00 AM – 11:58 AM  5 hr 58 min  1 stop  3 hr 10 min ATL
Delta · DL988, DL1497
$318 round trip`,
    flights: ["DL988", "DL1497"],
    date: null,
  },
  {
    name: "calendar invite",
    text: `Flight to New York (JetBlue B6 0623 / B6 1102)
When: 14 March 2025, 06:00 – 13:40
Where: LIT`,
    flights: ["B6623", "B61102"],
    date: "2025-03-14",
  },
  {
    name: "itinerary with a return (four flights)",
    text: `Outbound 2025-06-20: F9 1420 COS-DEN, F9 2215 DEN-LGA
Return 2025-06-27: F9 2216 LGA-DEN, F9 1421 DEN-COS`,
    flights: ["F91420", "F92215"],
    date: "2025-06-20",
    extra: ["F92216", "F91421"],
  },
  {
    name: "codeshare number with its operating flight: both numbers are read in order (D3), and the lookup then says AF 3584 is not in the data",
    text: `AF 3584 operated by Delta Air Lines DL 988
Departure: Thursday 13 March 2025`,
    flights: ["AF3584", "DL988"],
    date: "2025-03-13",
  },
  {
    name: "text message",
    text: "landing on hawaiian 51 then united 1729, monday dec 2 2024 ✈️",
    flights: ["HA51", "UA1729"],
    date: "2024-12-02",
  },
  {
    name: "regional flight sold under a mainline number",
    text: `American Eagle AA 3390 operated by PSA Airlines
SAT → DFW  Mon, 10/7/2024`,
    flights: ["AA3390"],
    date: "2024-10-07",
  },
  {
    name: "a plain list",
    text: "dl988 dl1497",
    flights: ["DL988", "DL1497"],
    date: null,
  },
];
