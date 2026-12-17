// The published showcase files, and what the page must show for them whatever trips they hold:
// worked out here from the raw values, not with the formatting code under test.
import { join } from "node:path";
import type { RouteFile, ShowcaseIndex } from "@contract";
import { filesIn } from "./committed";

export const publishedFiles = (): Record<string, unknown> =>
  filesIn(join(process.cwd(), "..", "site-data", "showcase"));

const MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
const month = (date: string) =>
  `${MONTHS[Number(date.slice(5, 7)) - 1] ?? "?"} ${date.slice(0, 4)}`;

/** The route heading, the period, and each compared itinerary's result, better one first. */
export function publishedLanding(): { heading: string; period: string; cards: string[][] } {
  const files = publishedFiles();
  const index = files["index.json"] as ShowcaseIndex;
  const landing = files["landing.json"] as RouteFile;
  const period = `${month(index.period.start)} – ${month(index.period.end)}`;
  const named = (code: string | undefined) => {
    const airport = index.airports.find((a) => a.code === code);
    if (!airport) throw new Error(`no airport ${String(code)}`);
    return `${airport.city} (${airport.code})`;
  };
  const [origin, dest] = landing.route_id.split("-");
  const [comparison] = landing.comparisons;
  if (!comparison) throw new Error("landing.json has no comparison");
  const cards = [comparison.itinerary_a, comparison.itinerary_b].map((id) => {
    const it = landing.itineraries.find((i) => i.itinerary_id === id);
    if (!it) throw new Error(`landing.json has no ${id}`);
    const { count_feasible: ok, paired_days: days } = it.result;
    return [
      `via ${it.hub}`,
      `worked on ${String(Math.round((100 * ok) / days))}% of ${String(days)} days, ${period}`,
      ...it.find.legs.map((leg) => leg.flight_number),
    ];
  });
  return { heading: `${named(origin)} to ${named(dest)}`, period, cards };
}
