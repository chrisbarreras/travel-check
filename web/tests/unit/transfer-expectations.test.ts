// The browser and the API compute the same transfer-time rates (specs/006 SC-003). The
// expectations were written by the API's code (api/scripts/expectations.py); here the
// browser's own `slackRate` must reproduce every one from the same daily series.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import type { ApiRoute, RouteFile } from "@contract";
import { slackRate } from "../../src/insights/slackRate";
import { apiFixture, apiFixtureDir, committedFiles } from "../fixtures/committed";

interface Case {
  route_id: string;
  itinerary_id: string;
  transfer_min: number;
  paired_days: number;
  count_feasible: number;
  status: "ok" | "insufficient_data";
  rate: number | null;
}

const data = JSON.parse(
  readFileSync(
    join(process.cwd(), "..", "shared", "test-cases", "transfer-expectations.json"),
    "utf8",
  ),
) as { boarding_cutoff_min: number; min_sample_days: number; cases: Case[] };

// Every route of the API's fixture, as the API sent it (tests/fixtures/api/routes/), over the
// committed showcase files for the showcase routes the API did not export.
const routes = new Map<string, RouteFile>();
for (const [name, file] of Object.entries(committedFiles())) {
  if (name.startsWith("routes/")) routes.set((file as RouteFile).route_id, file as RouteFile);
}
for (const name of readdirSync(join(apiFixtureDir, "routes"))) {
  const api = apiFixture(`routes/${name}`) as ApiRoute;
  routes.set(api.route.route_id, api.route);
}

describe("slackRate equals the API's rate for every itinerary (SC-003)", () => {
  it("covers at least 20 routes (SC-003)", () => {
    expect(new Set(data.cases.map((c) => c.route_id)).size).toBeGreaterThanOrEqual(20);
  });

  it.each(
    data.cases.map((c) => [`${c.itinerary_id} at ${String(c.transfer_min)} min`, c] as const),
  )("%s", (_name, c) => {
    const it = routes.get(c.route_id)?.itineraries.find((i) => i.itinerary_id === c.itinerary_id);
    if (!it) throw new Error(`no itinerary ${c.itinerary_id}`);
    expect(
      slackRate(it.daily, c.transfer_min, data.boarding_cutoff_min, data.min_sample_days),
    ).toEqual({
      paired_days: c.paired_days,
      count_feasible: c.count_feasible,
      status: c.status,
      rate: c.rate,
    });
  });
});
