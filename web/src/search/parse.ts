// Reads flight numbers and a date from pasted text or a /check link (specs/007-route-search
// FR-006, FR-011, research R6). Pure: the text never leaves the browser; only the numbers and
// the date are sent to the data service (decision D11).
import { KNOWN_CODES, NAME_CODES, REGIONAL_OPERATORS } from "./airlines";

export interface Flight {
  airline: string;
  number: number;
}

export interface TripQuery {
  /** The flights to look up, in the order of the text: the first three, or the first two of four. */
  flights: Flight[];
  /** ISO date, or null. */
  date: string | null;
  /** Further flight numbers, each once. */
  extra: Flight[];
  /** What could not be read, in plain words. */
  problems: string[];
}

/** The most flights one lookup takes: a trip with two stops (specs/010). */
export const MAX_FLIGHTS = 3;

export const flightCode = (f: Flight): string => `${f.airline}${String(f.number)}`;

const MONTHS = [
  "jan",
  "feb",
  "mar",
  "apr",
  "may",
  "jun",
  "jul",
  "aug",
  "sep",
  "oct",
  "nov",
  "dec",
] as const;
const MONTH =
  "(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\\.?";
const ORD = "(?:st|nd|rd|th)?";
// After a flight number: no further digit, letter, or time or decimal part.
const NUMBER_END = "(?![0-9A-Za-z]|[:.,][0-9])";

const CODE_RE = new RegExp(
  `(?<![A-Za-z0-9#$])([A-Za-z0-9]{2})(\\s?)(?:flight\\s*|#\\s*)?0*([1-9][0-9]{0,3})${NUMBER_END}`,
  "g",
);
const NAME_RE = new RegExp(
  `(?<![A-Za-z])(${NAME_CODES.map(([n]) => n.replace(" ", "\\s+")).join("|")})` +
    `(?:\\s+(?:air\\s*lines|airlines|airways))?\\s+((?:flight\\s*)?(?:#\\s*)?)0*([1-9][0-9]{0,3})${NUMBER_END}`,
  "gi",
);

interface Found<T> {
  at: number;
  value: T;
}

function codeFlights(text: string): Found<Flight>[] {
  const out: Found<Flight>[] = [];
  for (const m of text.matchAll(CODE_RE)) {
    const raw = m[1] ?? "";
    const code = raw.toUpperCase();
    if (!KNOWN_CODES.has(code) || !/[A-Z]/.test(code)) continue;
    // Lower-case codes only when written against the number ("dl988"): "as 12" is prose.
    if (raw !== code && m[2] !== "") continue;
    out.push({ at: m.index, value: { airline: code, number: Number(m[3]) } });
  }
  return out;
}

function nameFlights(text: string): Found<Flight>[] {
  const out: Found<Flight>[] = [];
  for (const m of text.matchAll(NAME_RE)) {
    const name = (m[1] ?? "").toLowerCase().replace(/\s+/g, " ");
    const code = NAME_CODES.find(([n]) => n === name)?.[1];
    const number = Number(m[3]);
    // "Delta 2025 itinerary" is a year, not a flight: a 4-digit 1900-2099 number after a name
    // counts only after "flight" or "#" (review round 1).
    const year = number >= 1900 && number <= 2099 && (m[2] ?? "").trim() === "";
    if (code && !year) out.push({ at: m.index, value: { airline: code, number } });
  }
  return out;
}

/** The years the data service accepts (specs/007 contracts/api.md). */
export const YEARS = { min: 2000, max: 2100 } as const;

function iso(year: number, month: number, day: number): string | null {
  const d = new Date(Date.UTC(year, month - 1, day));
  if (d.getUTCFullYear() !== year || d.getUTCMonth() !== month - 1 || d.getUTCDate() !== day) {
    return null;
  }
  return d.toISOString().slice(0, 10);
}

const monthNumber = (name: string): number =>
  MONTHS.indexOf(name.toLowerCase().slice(0, 3) as (typeof MONTHS)[number]) + 1;

type DateFind = Found<{ raw: string; iso: string | null; problem: string | null }>;

function dates(text: string): DateFind[] {
  const out: DateFind[] = [];
  const add = (at: number, raw: string, found: string | null, problem?: string) => {
    const year = found ? Number(found.slice(0, 4)) : 0;
    const outside = found !== null && (year < YEARS.min || year > YEARS.max);
    const value = outside ? null : found;
    if (outside)
      problem = `"${raw}" is outside the years ${String(YEARS.min)} to ${String(YEARS.max)}`;
    out.push({
      at,
      value: {
        raw,
        iso: value,
        problem: problem ?? (value === null ? `"${raw}" is not a date` : null),
      },
    });
  };
  for (const m of text.matchAll(/\b(\d{4})-(\d{2})-(\d{2})\b/g)) {
    add(m.index, m[0], iso(Number(m[1]), Number(m[2]), Number(m[3])));
  }
  for (const m of text.matchAll(/\b(\d{1,2})\/(\d{1,2})\/(\d{2,4})\b/g)) {
    const [a, b, y] = [Number(m[1]), Number(m[2]), m[3] ?? ""];
    if (y.length !== 4) {
      add(m.index, m[0], null, `"${m[0]}" has a two-digit year; write the year in full`);
    } else if (a > 12) {
      const pad = (n: number) => String(n).padStart(2, "0");
      add(m.index, m[0], null, `"${m[0]}" looks day first; write it as ${y}-${pad(b)}-${pad(a)}`);
    } else {
      add(m.index, m[0], iso(Number(y), a, b));
    }
  }
  const monthDay = new RegExp(`\\b${MONTH}\\s+(\\d{1,2})${ORD},?\\s+(\\d{4})\\b`, "gi");
  for (const m of text.matchAll(monthDay)) {
    add(m.index, m[0], iso(Number(m[3]), monthNumber(m[1] ?? ""), Number(m[2])));
  }
  const dayMonth = new RegExp(`\\b(\\d{1,2})${ORD}\\s+${MONTH},?\\s+(\\d{4})\\b`, "gi");
  for (const m of text.matchAll(dayMonth)) {
    add(m.index, m[0], iso(Number(m[3]), monthNumber(m[2] ?? ""), Number(m[1])));
  }
  if (out.length === 0) {
    const noYear = new RegExp(`\\b${MONTH}\\s+(\\d{1,2})${ORD}\\b(?!,?\\s+\\d)`, "i");
    const m = noYear.exec(text);
    if (m) add(m.index, m[0], null, `"${m[0]}" has no year`);
  }
  return out.sort((x, y) => x.at - y.at);
}

/** Whether the text is only flight numbers and dates, with separators or a word between. */
function isBareList(text: string, found: readonly DateFind[]): boolean {
  let rest = text;
  for (const d of found) rest = rest.replace(d.value.raw, " ");
  rest = rest
    .replace(NAME_RE, " ")
    .replace(CODE_RE, (all, code: string) => (KNOWN_CODES.has(code.toUpperCase()) ? " " : all));
  return !/[a-z0-9]/i.test(rest.replace(/\b(?:then|and|on|flights?)\b/gi, " "));
}

/** The mentions of flights in order. One flight written twice in a row as name and code, or
 * again in brackets ("Delta 988 (DL988)"), is one mention. */
function mentions(text: string): Flight[] {
  const all = [
    ...codeFlights(text).map((f) => ({ ...f, form: "code" })),
    ...nameFlights(text).map((f) => ({ ...f, form: "name" })),
  ].sort((a, b) => a.at - b.at);
  const kept: { value: Flight; form: string; repeated: boolean }[] = [];
  for (const f of all) {
    const last = kept.at(-1);
    const again = f.form !== last?.form || text[f.at - 1] === "(";
    if (last && !last.repeated && flightCode(last.value) === flightCode(f.value) && again) {
      last.repeated = true; // a third mention is the next flight
    } else {
      kept.push({ value: f.value, form: f.form, repeated: false });
    }
  }
  return kept.map((f) => f.value);
}

const distinct = (flights: readonly Flight[]): Flight[] =>
  flights.filter((f, k) => flights.findIndex((g) => flightCode(g) === flightCode(f)) === k);

/**
 * The flights to look up, and the others. A number can fly twice in one booking, so repeats in
 * a list of exactly three or four flights are kept where they make sense (D44): three flights
 * with two numbers are one trip, and four are two there and two back. Otherwise each number is
 * taken once: in a longer text it is mostly the same flight mentioned again.
 */
function split(flights: readonly Flight[], listed: boolean): [Flight[], Flight[]] {
  const unique = distinct(flights);
  if (listed && flights.length === MAX_FLIGHTS && unique.length === 2) return [[...flights], []];
  const pairs = [flights.slice(0, 2), flights.slice(2)] as [Flight[], Flight[]];
  if (listed && flights.length === 4 && unique.length === 3) {
    if (pairs.every((p) => distinct(p).length === 2)) return pairs;
  }
  // Four flights are almost always one stop out and one stop back (decision D42).
  const take = unique.length === 4 ? 2 : MAX_FLIGHTS;
  return [unique.slice(0, take), unique.slice(take)];
}

/** `listed`: the flights were written as a list, not found in a longer text. */
function assemble(
  found: Flight[],
  date: string | null,
  problems: string[],
  listed: boolean,
): TripQuery {
  const [flights, extra] = split(found, listed);
  const operators = [...new Set(found.map((f) => f.airline))].filter((c) =>
    REGIONAL_OPERATORS.has(c),
  );
  return {
    flights,
    date,
    extra,
    problems: [
      ...problems,
      ...operators.map(
        (c) =>
          `${c} is an operating airline: look up the number shown by the airline that sells the flight, for example Delta or United.`,
      ),
    ],
  };
}

/** Reads free text: the flight numbers in order, and the first date. */
export function parseTrip(text: string): TripQuery {
  const found = dates(text);
  const first = found[0];
  const date = first?.value.iso ?? null;
  const problems = first?.value.problem ? [first.value.problem] : [];
  return assemble(mentions(text), date, problems, isBareList(text, found));
}

/** Reads `?flights=DL988,DL1497&date=2025-03-14`. */
export function parseCheckLink(search: string): TripQuery {
  const params = new URLSearchParams(search);
  const raw = params.get("flights") ?? "";
  const problems: string[] = [];
  const flights: Flight[] = [];
  for (const part of raw.split(",").map((p) => p.trim().replace(/\s+/g, ""))) {
    if (part === "") continue;
    const m = /^([A-Za-z0-9]{2})0*([1-9][0-9]{0,3})$/.exec(part);
    if (m && /[A-Za-z]/.test(m[1] ?? "")) {
      flights.push({ airline: (m[1] ?? "").toUpperCase(), number: Number(m[2]) });
    } else {
      problems.push(`"${part}" is not a flight number`);
    }
  }
  if (flights.length === 0 && problems.length === 0)
    problems.push("The link has no flight numbers.");
  const rawDate = params.get("date");
  let date: string | null = null;
  if (rawDate) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(rawDate);
    date = m ? iso(Number(m[1]), Number(m[2]), Number(m[3])) : null;
    const year = date ? Number(date.slice(0, 4)) : 0;
    if (date !== null && (year < YEARS.min || year > YEARS.max)) {
      date = null;
      problems.push(
        `"${rawDate}" is outside the years ${String(YEARS.min)} to ${String(YEARS.max)}`,
      );
    } else if (date === null) problems.push(`"${rawDate}" is not a date such as 2025-03-14`);
  }
  const query = assemble(flights, date, problems, true);
  // Two equal numbers in a link are two flights under one number (specs/011 FR-012).
  return flights.length === 2 ? { ...query, flights, extra: [] } : query;
}

/** The link for a query: `?flights=DL988,DL1497&date=2025-03-14`. */
export function checkLink(query: Pick<TripQuery, "flights" | "date">): string {
  const flights = query.flights.map(flightCode).join(",");
  return `?flights=${flights}${query.date ? `&date=${query.date}` : ""}`;
}

/**
 * For a date outside the data period, the month of the period with the same calendar month
 * (FR-010), as `YYYY-MM`; null for a date inside the period.
 */
export function monthFor(date: string, period: { start: string; end: string }): string | null {
  if (date >= period.start && date <= period.end) return null;
  const month = Number(date.slice(5, 7));
  const startYear = Number(period.start.slice(0, 4));
  const startMonth = Number(period.start.slice(5, 7));
  const endYear = Number(period.end.slice(0, 4));
  const year = month >= startMonth || startYear === endYear ? startYear : endYear;
  return `${String(year)}-${String(month).padStart(2, "0")}`;
}
