// Airport type-ahead (specs/007-route-search FR-001): by code, city or name, ignoring case and
// accents. Pure.

export interface AirportOption {
  code: string;
  name: string;
  city: string;
}

const fold = (s: string): string => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

const words = (s: string): string[] =>
  fold(s)
    .split(/[^a-z0-9]+/)
    .filter(Boolean);

/** How well an airport matches: 0 exact code, 1 city start, 2 code start, 3 a word start. */
function score(a: AirportOption, q: string): number | null {
  const code = a.code.toLowerCase();
  if (code === q) return 0;
  if (fold(a.city).startsWith(q)) return 1;
  if (code.startsWith(q)) return 2;
  if ([...words(a.city), ...words(a.name)].some((w) => w.startsWith(q))) return 3;
  if (q.includes(" ") && fold(`${a.city} ${a.name}`).includes(q)) return 3;
  return null;
}

export function matchAirports<T extends AirportOption>(
  airports: readonly T[],
  text: string,
  limit = 8,
): T[] {
  const q = fold(text.trim());
  if (q === "") return [];
  return airports
    .map((a) => ({ a, s: score(a, q) }))
    .filter((x): x is { a: T; s: number } => x.s !== null)
    .sort(
      (x, y) => x.s - y.s || x.a.city.localeCompare(y.a.city) || x.a.code.localeCompare(y.a.code),
    )
    .slice(0, limit)
    .map((x) => x.a);
}

export const airportText = (a: AirportOption): string => `${a.city} (${a.code})`;
