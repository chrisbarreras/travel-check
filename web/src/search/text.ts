// Wording for search results (specs/007-route-search contracts/search-ui.md). Pure.
import type { MonthRate } from "@contract";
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
    return `${head} it did not operate as a connection that month.`;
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

export const ACCEPTED_FORMS = "Use forms like DL 988, DL988 or Delta 988, one or two flights.";
