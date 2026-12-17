// Times, durations and dates for display. The schedule's times are minutes after local
// midnight at each airport, so the browser does no time-zone arithmetic (constitution IV).
import type { DataPeriod } from "@contract";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "12:38 pm", with the number of days after the departure day for times past midnight. */
export function localTime(minutes: number): { text: string; dayOffset: number } {
  if (!Number.isInteger(minutes) || minutes < 0) {
    throw new RangeError(`localTime: invalid minutes ${String(minutes)}`);
  }
  const dayOffset = Math.floor(minutes / 1440);
  const ofDay = minutes % 1440;
  const hour24 = Math.floor(ofDay / 60);
  const minute = ofDay % 60;
  const hour12 = hour24 % 12 === 0 ? 12 : hour24 % 12;
  const suffix = hour24 < 12 ? "am" : "pm";
  return {
    text: `${String(hour12)}:${String(minute).padStart(2, "0")} ${suffix}`,
    dayOffset,
  };
}

// The airports of the U.S. domestic data on the other side of the date line: Guam, Saipan,
// Rota and Tinian, a calendar day ahead of all the others.
const DAY_AHEAD: ReadonlySet<string> = new Set(["GUM", "SPN", "ROP", "TIQ"]);

/**
 * Days between the departure day and the arrival day, both in local time. The schedule gives
 * clock times (0–1439) and the travel time, so the arrival clock minus the departure clock
 * plus travel time is the airports' clock difference, taken within half a day either way.
 * A flight across the date line differs by more, so its calendar day is added. No time-zone
 * data is needed or used.
 */
export function arrivalDayOffset(
  schedule: { dep_local_min: number; arr_local_min: number; travel_min: number },
  from: string,
  to: string,
): number {
  const atOriginClock = schedule.dep_local_min + schedule.travel_min;
  const clockDifference =
    ((((schedule.arr_local_min - atOriginClock) % 1440) + 1440 + 720) % 1440) - 720;
  const dateLine = Number(DAY_AHEAD.has(to)) - Number(DAY_AHEAD.has(from));
  return Math.floor((atOriginClock + clockDifference) / 1440) + dateLine;
}

/** " +1 day" after an arrival's clock time, or nothing on the day of departure. */
export function dayOffsetText(offset: number): string {
  const n = Math.abs(offset);
  return offset === 0 ? "" : ` ${offset > 0 ? "+" : "−"}${String(n)} ${n === 1 ? "day" : "days"}`;
}

/** "1 h 39 min", "45 min" or "1 h". */
export function duration(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours === 0) return `${String(rest)} min`;
  return rest === 0 ? `${String(hours)} h` : `${String(hours)} h ${String(rest)} min`;
}

function calendarDate(text: string): { year: number; month: number; day: number } {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(text);
  const month = Number(match?.[2]);
  const day = Number(match?.[3]);
  if (!match || month < 1 || month > 12 || day < 1 || day > 31) {
    throw new RangeError(`invalid date ${text}`);
  }
  return { year: Number(match[1]), month, day };
}

function monthYear(text: string): string {
  const { year, month } = calendarDate(text);
  return `${MONTHS[month - 1] ?? ""} ${String(year)}`;
}

/** "Jul 2024 – Jun 2025". */
export function periodText(period: DataPeriod): string {
  return `${monthYear(period.start)} – ${monthYear(period.end)}`;
}

/** Quarters such as "2024-3" to "2025-2", as months: "Jul 2024 – Jun 2025". */
export function quartersText(quarters: readonly string[]): string {
  const month = (quarter: string | undefined, end: boolean) => {
    const match = /^(\d{4})-([1-4])$/.exec(quarter ?? "");
    if (!match) throw new RangeError(`quartersText: invalid quarter ${String(quarter)}`);
    return `${MONTHS[3 * Number(match[2]) - (end ? 1 : 3)] ?? ""} ${match[1] ?? ""}`;
  };
  return `${month(quarters[0], false)} – ${month(quarters.at(-1), true)}`;
}

/** The UTC calendar date of a timestamp such as "2026-11-26T21:10:45+00:00": "26 Nov 2026". */
export function builtDate(timestamp: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})T\d{2}:\d{2}/.exec(timestamp);
  const parsed = new Date(timestamp);
  if (!match || Number.isNaN(parsed.getTime())) {
    throw new RangeError(`builtDate: invalid timestamp ${timestamp}`);
  }
  // Reject impossible calendar dates, which Date would otherwise roll over (31 Feb → 3 Mar).
  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const literal = new Date(Date.UTC(year, month - 1, day));
  if (literal.getUTCMonth() !== month - 1 || literal.getUTCDate() !== day) {
    throw new RangeError(`builtDate: invalid date ${timestamp}`);
  }
  const name = MONTHS[parsed.getUTCMonth()] ?? "";
  return `${String(parsed.getUTCDate())} ${name} ${String(parsed.getUTCFullYear())}`;
}
