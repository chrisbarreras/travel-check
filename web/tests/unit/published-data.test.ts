// The published showcase files, whatever trips they hold: the app accepts every one, and its
// own calculation gives every published result (specs/011 D53).
import { describe, expect, it } from "vitest";
import type { RouteFile, ShowcaseIndex } from "@contract";
import { buildLandingView, memorySource } from "../../src/data";
import { slackRate } from "../../src/insights/slackRate";
import { publishedFiles } from "../fixtures/published";

const files = publishedFiles();
const index = files["index.json"] as ShowcaseIndex;

describe("the published showcase files", () => {
  it("load, validate and make a landing page", async () => {
    const source = memorySource(files);
    const [i, landing, manifest] = await Promise.all([
      source.getIndex(),
      source.getLanding(),
      source.getManifest(),
    ]);
    if (!i.ok || !landing.ok || !manifest.ok) throw new Error("a published file was rejected");
    expect(buildLandingView(i.value, landing.value, manifest.value).ok).toBe(true);
  });

  it.each(index.routes.map((r) => r.route_id))("%s: every result recomputes", async (id) => {
    const route = await memorySource(files).getRoute(id);
    if (!route.ok) throw new Error(`${id} was rejected`);
    const file = files[`routes/${id}.json`] as RouteFile;
    expect(file.period).toEqual(index.period);
    const a = index.assumptions;
    for (const it_ of file.itineraries) {
      const got = slackRate(
        it_.daily,
        it_.min_connection_min,
        a.boarding_cutoff_min,
        a.min_sample_days,
      );
      expect(got, it_.itinerary_id).toEqual({
        status: it_.result.status,
        rate: it_.result.rate,
        paired_days: it_.result.paired_days,
        count_feasible: it_.result.count_feasible,
      });
    }
  });
});
