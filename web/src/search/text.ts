// Wording for search results (specs/007-route-search contracts/search-ui.md). Pure.
import type { LookupMatch, MonthRate } from "@contract";

type TripDay = NonNullable<LookupMatch["on_date"]>;
import { percentOf } from "../format";

const MONTH_NAMES = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

/** "March 2025" for "2025-03". */
export function monthName(key: string): string {
  return `${MONTH_NAMES[Number(key.slice(5, 7)) - 1] ?? ""} ${key.slice(0, 4)}`;
}

const days = (n: number) => `${String(n)} ${n === 1 ? "day" : "days"}`;

/**
 * The same calendar month's history (FR-010), never a forecast: "History for March 2025:
 * worked on 82% of 22 days", or insufficient data with its sample.
 */
export function historyText(key: string, month: MonthRate | null | undefined): string {
  const head = `History for ${monthName(key)}:`;
  if (!month || month.status === "no_flights" || month.paired_days === 0) {
    return `${head} no days counted that month.`;
  }
  if (month.status !== "ok" || month.rate === null) {
    return `${head} insufficient data (${days(month.paired_days)}).`;
  }
  const feasible = Math.round(month.rate * month.paired_days);
  return `${head} worked on ${String(percentOf(feasible, month.paired_days))}% of ${days(month.paired_days)}.`;
}

/** "Fri 14 Mar 2025" for "2025-03-14". */
export function dayText(iso: string): string {
  const d = new Date(`${iso}T00:00:00Z`);
  return d.toLocaleDateString("en-US", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

/** After a flight number (FR-009); `period` as `periodText` writes it. */
export function notInData(period: string): string {
  return `is not in the U.S. on-time data for ${period}. This happens with another airline’s codeshare number, flights outside the U.S., flights newer than the data, and airlines that do not report. Try the number of the airline that operates the flight.`;
}

export const ACCEPTED_FORMS = "Use forms like DL 988, DL988 or Delta 988, one to three flights.";

/** What is known about a trip on one past day. The service does not say how the day went, and
 * neither may this text (constitution I; specs/011 FR-009, FR-010). */
export const tripDayText = (date: string, state: TripDay): string => {
  const day = dayText(date);
  return {
    connected: `The flights were scheduled to connect on ${day}. Whether they did that day is not shown here`,
    not_counted: `The flights were scheduled to connect on ${day}, but that day is not counted: a flight’s recorded times are missing or inconsistent`,
    outside_data: `Not known for ${day}: part of the trip is outside the data period`,
    not_connected: `The flights were not scheduled to connect on ${day}`,
  }[state];
};

/**
 * The message for a day on which no covered trip with the asked numbers was scheduled to connect.
 * Only when the numbers were on a covered trip's flights that day (`numbersKnown`) does that
 * speak for the asked flights: otherwise they flew at other times, where they may well have
 * connected (specs/011 review round 4). One number only asks about covered itineraries.
 * A covered two-stop trip may have used one or two of the numbers: say "one-stop" (round 5).
 */
export function notOnDateText(date: string, flights: number, numbersKnown: boolean): string {
  const day = dayText(date);
  const trip = flights > 2 ? "trip" : "one-stop itinerary";
  const said =
    flights === 1
      ? `No covered one-stop itinerary that uses this flight was scheduled to connect on ${day}.`
      : numbersKnown
        ? `These flights were not scheduled to connect${flights > 2 ? " as a trip" : ""} on ${day}.`
        : `On ${day}, these flight numbers were not ${flights > 2 ? "all" : "both"} on the flights of a covered ${trip}, so whether they connected that day is not known here.`;
  return `${said} The result over the whole period:`;
}

/**
 * Small-sample feedback (specs/008 FR-008, constitution I): counts, labelled as too few for a
 * rate, with the plain-language range. Never a percentage. `what` is "worked" or "arrived
 * on time".
 */
export function smallSampleText(
  what: string,
  s: { observed_days: number; count: number; low_tenths: number; high_tenths: number },
): string {
  return `${what} on ${String(s.count)} of the ${String(s.observed_days)} days we saw — too few days for a rate; roughly between ${String(s.low_tenths)} and ${String(s.high_tenths)} in 10 days`;
}

const BANDS: Readonly<Record<string, string>> = {
  lt45: "under 45 minutes",
  "45_59": "45–59 minutes",
  "60_89": "60–89 minutes",
  "90_119": "90–119 minutes",
  ge120: "2 hours or more",
};

/** "a 60–89 minute layover" wording for a layover band. */
export const bandText = (band: string): string => BANDS[band] ?? band;

/** The definition of a flight record's rate (docs/methodology.md, feature 008). */
export const ON_TIME =
  "Share of the flight’s scheduled days on which it arrived less than 15 minutes after its scheduled arrival (the U.S. DOT standard). Days it was cancelled or diverted count as not on time. Days with no reported arrival time are not counted.";
export const ON_TIME_ANCHOR =
  "docs/methodology.md#phase-2-when-an-itinerary-is-not-covered-feature-008-coverage-fallbacks";

export const TWO_STOP_ANCHOR =
  "docs/methodology.md#phase-2-trips-with-two-stops-feature-010-multi-stop";

/** "92%" for a share above zero; "under 1%" when it would round to nothing. */
export function shareText(share: number): string {
  const whole = Math.round(share * 100);
  return whole === 0 && share > 0 ? "under 1%" : `${String(whole)}%`;
}

/** "1,371,820". */
export const count = (n: number): string => n.toLocaleString("en-US");
