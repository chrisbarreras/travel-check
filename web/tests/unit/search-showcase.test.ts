// Example-route search from the static files (specs/007-route-search FR-014, SC-007).
import { describe, expect, it } from "vitest";
import type { RouteFile } from "@contract";
import { showcaseLookup } from "../../src/search/showcase";
import { committedFiles, committedIndex } from "../fixtures/committed";

const files = committedFiles();
const routes = committedIndex().routes.map((r) => files[`routes/${r.route_id}.json`] as RouteFile);
const flight = (code: string) => ({ airline: code.slice(0, 2), number: Number(code.slice(2)) });

describe("showcaseLookup", () => {
  const lit = routes.find((r) => r.route_id === "LIT-LGA");
  const first = lit?.itineraries[0];
  if (!first) throw new Error("LIT-LGA has itineraries");
  const [inbound, outbound] = first.find.legs.map((l) => l.flight_number);
  if (!inbound || !outbound) throw new Error("two legs");

  it("finds every example itinerary by its usual numbers", () => {
    for (const r of routes) {
      for (const it of r.itineraries) {
        const codes = it.find.legs.map((l) => flight(l.flight_number));
        const got = showcaseLookup(routes, codes);
        expect(got.matches.map((m) => m.itinerary.itinerary_id)).toContain(it.itinerary_id);
        expect(got.swapped).toBe(false);
      }
    }
  });

  it("tries the reversed order and says so", () => {
    const got = showcaseLookup(routes, [flight(outbound), flight(inbound)]);
    expect(got.swapped).toBe(true);
    expect(got.matches.map((m) => m.itinerary.itinerary_id)).toContain(first.itinerary_id);
  });

  it("lists the itineraries using one number, either leg", () => {
    const got = showcaseLookup(routes, [flight(inbound)]);
    expect(got.matches.length).toBeGreaterThan(0);
    expect(
      got.matches.every((m) => m.itinerary.find.legs.some((l) => l.flight_number === inbound)),
    ).toBe(true);
    const out = showcaseLookup(routes, [flight(outbound)]);
    expect(out.matches.map((m) => m.itinerary.itinerary_id)).toContain(first.itinerary_id);
  });

  it("finds nothing for a number on no example route", () => {
    expect(showcaseLookup(routes, [flight("ZZ9999")]).matches).toEqual([]);
    expect(showcaseLookup(routes, []).matches).toEqual([]);
  });
});
