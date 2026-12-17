// Browse rows and airport type-ahead (specs/007-route-search FR-001 to FR-003).
import { describe, expect, it } from "vitest";
import type { RouteFile, ShowcaseItinerary } from "@contract";
import { matchAirports } from "../../src/search/airports";
import { browseRows, byFeasibility, NO_FILTERS, timeOfDay } from "../../src/search/browse";
import { clone, committedFiles, committedIndex } from "../fixtures/committed";

const files = committedFiles();
const route = (id: string) => clone(files[`routes/${id}.json`] as RouteFile);

function withResult(it: ShowcaseItinerary, rate: number | null, paired: number): ShowcaseItinerary {
  return {
    ...it,
    result: {
      ...it.result,
      status: rate === null ? "insufficient_data" : "ok",
      rate,
      paired_days: paired,
      count_feasible: rate === null ? 0 : Math.round(rate * paired),
    },
  };
}

describe("timeOfDay (FR-003)", () => {
  it.each([
    [0, "morning"],
    [719, "morning"],
    [720, "afternoon"],
    [1079, "afternoon"],
    [1080, "evening"],
    [1439, "evening"],
  ])("%i → %s", (minute, bucket) => {
    expect(timeOfDay(minute)).toBe(bucket);
  });
});

describe("browseRows (FR-002, FR-003)", () => {
  const lit = route("LIT-LGA");

  it("lists every itinerary by feasibility, insufficient data last", () => {
    const base = lit.itineraries[0];
    if (!base) throw new Error("no itinerary");
    const its = [
      withResult({ ...base, itinerary_id: "a" }, 0.5, 40),
      withResult({ ...base, itinerary_id: "b" }, null, 10),
      withResult({ ...base, itinerary_id: "c" }, 0.9, 40),
      withResult({ ...base, itinerary_id: "d" }, 0.9, 60),
    ];
    const got = browseRows({ ...lit, itineraries: its }, NO_FILTERS);
    expect(got.rows.map((i) => i.itinerary_id)).toEqual(["d", "c", "a", "b"]);
    expect(got.hidden).toBe(0);
  });

  it("orders the committed route consistently", () => {
    const got = browseRows(lit, NO_FILTERS);
    expect(got.rows).toHaveLength(lit.itineraries.length);
    expect(got.rows).toEqual([...got.rows].sort(byFeasibility));
  });

  it("filters by hub, airline and time of day and counts what is hidden", () => {
    const all = browseRows(lit, NO_FILTERS);
    const hub = all.hubs[0] ?? "";
    const byHub = browseRows(lit, { ...NO_FILTERS, hubs: [hub] });
    expect(byHub.rows.every((i) => i.hub === hub)).toBe(true);
    expect(byHub.hidden).toBe(lit.itineraries.length - byHub.rows.length);
    const airline = all.airlines[0] ?? "";
    const byAirline = browseRows(lit, { ...NO_FILTERS, airlines: [airline] });
    expect(byAirline.rows.every((i) => i.airline === airline || i.airline_out === airline)).toBe(
      true,
    );
    const mornings = browseRows(lit, { ...NO_FILTERS, times: ["morning"] });
    expect(mornings.rows.every((i) => i.schedule.dep_local_min < 720)).toBe(true);
    const both = browseRows(lit, { ...NO_FILTERS, hubs: [hub], times: ["morning"] });
    expect(both.rows.every((i) => i.hub === hub && i.schedule.dep_local_min < 720)).toBe(true);
  });

  it("a minimum rate excludes insufficient data and says so", () => {
    const base = lit.itineraries[0];
    if (!base) throw new Error("no itinerary");
    const its = [
      withResult({ ...base, itinerary_id: "a" }, 0.5, 40),
      withResult({ ...base, itinerary_id: "b" }, null, 10),
      withResult({ ...base, itinerary_id: "c" }, 0.9, 40),
    ];
    const got = browseRows({ ...lit, itineraries: its }, { ...NO_FILTERS, minRate: 0.8 });
    expect(got.rows.map((i) => i.itinerary_id)).toEqual(["c"]);
    expect(got.hidden).toBe(2);
    expect(got.hiddenInsufficient).toBe(1);
    const none = browseRows({ ...lit, itineraries: its }, NO_FILTERS);
    expect(none.rows).toHaveLength(3);
  });

  it("a date in the period keeps the itineraries with a counted day then", () => {
    const base = lit.itineraries[0];
    if (!base) throw new Error("no itinerary");
    const its = [
      { ...base, itinerary_id: "a", daily: { ...base.daily, day_offset: [0, 1, 2] } },
      { ...base, itinerary_id: "b", daily: { ...base.daily, day_offset: [1, 2, 3] } },
    ];
    const r = { ...lit, itineraries: its };
    const day0 = browseRows(r, { ...NO_FILTERS, date: lit.period.start });
    expect(day0.rows.map((i) => i.itinerary_id)).toEqual(["a"]);
    const outside = browseRows(r, { ...NO_FILTERS, date: "2026-03-14" });
    expect(outside.rows).toHaveLength(2);
  });
});

describe("matchAirports (FR-001)", () => {
  const airports = committedIndex().airports;

  it.each([
    ["Little", "LIT"],
    ["LIT", "LIT"],
    ["lit", "LIT"],
    ["little rock", "LIT"],
  ])("%s offers %s first", (text, code) => {
    expect(matchAirports(airports, text)[0]?.code).toBe(code);
  });

  it("finds by any word of the city or name, ignoring accents", () => {
    const sanAntonio = matchAirports(airports, "san");
    expect(sanAntonio.map((a) => a.code)).toEqual(expect.arrayContaining(["SAT", "SJC"]));
    const accented = matchAirports(
      [{ code: "SJU", city: "San Juan", name: "Luis Muñoz Marín International" }],
      "munoz",
    );
    expect(accented.map((a) => a.code)).toEqual(["SJU"]);
  });

  it("offers nothing for empty text and caps the list", () => {
    expect(matchAirports(airports, "  ")).toEqual([]);
    expect(matchAirports(airports, "a", 3).length).toBeLessThanOrEqual(3);
  });
});
