// The paste box's reader (specs/007-route-search FR-006, SC-005, research R6).
import { describe, expect, it } from "vitest";
import { checkLink, flightCode, monthFor, parseCheckLink, parseTrip } from "../../src/search/parse";
import { TRIP_TEXTS } from "../fixtures/trip-texts";

const codes = (text: string) => parseTrip(text).flights.map(flightCode);

describe("parseTrip on real-world formats (SC-005)", () => {
  it("has at least 10 fixtures", () => {
    expect(TRIP_TEXTS.length).toBeGreaterThanOrEqual(10);
  });
  for (const t of TRIP_TEXTS) {
    it(t.name, () => {
      const got = parseTrip(t.text);
      expect(got.flights.map(flightCode)).toEqual(t.flights);
      expect(got.date).toBe(t.date);
      expect(got.extra.map(flightCode)).toEqual(t.extra ?? []);
    });
  }
});

describe("flight numbers", () => {
  it("reads codes with or without a space and leading zeros", () => {
    expect(codes("DL 988")).toEqual(["DL988"]);
    expect(codes("DL0988")).toEqual(["DL988"]);
    expect(codes("dl988")).toEqual(["DL988"]);
    expect(codes("DL#988")).toEqual(["DL988"]);
    expect(codes("UA flight 12")).toEqual(["UA12"]);
  });

  it("reads common airline names", () => {
    expect(codes("Delta 988")).toEqual(["DL988"]);
    expect(codes("Delta Air Lines 988")).toEqual(["DL988"]);
    expect(codes("American Airlines flight 100")).toEqual(["AA100"]);
    expect(codes("JetBlue 623")).toEqual(["B6623"]);
    expect(codes("Spirit 9")).toEqual(["NK9"]);
  });

  it("does not read a year after an airline name (review round 1)", () => {
    expect(codes("Delta 2025 itinerary DL988 DL1497 on Mar 14, 2025")).toEqual(["DL988", "DL1497"]);
    expect(codes("Our Alaska 2025 trip: AS 3402 then AS 1189")).toEqual(["AS3402", "AS1189"]);
    expect(codes("Delta flight 2025")).toEqual(["DL2025"]);
    expect(codes("Delta 1497")).toEqual(["DL1497"]);
  });

  it("reads digit-letter codes", () => {
    expect(codes("9E 4021 and B6 12")).toEqual(["9E4021", "B612"]);
  });

  it("ignores what is not a flight number", () => {
    expect(codes("Departs 10:45, arrives 13:05")).toEqual([]);
    expect(codes("Total $1,497.00")).toEqual([]);
    expect(codes("Confirmation ABDL988X")).toEqual([]);
    expect(codes("Seat 23C, gate B12")).toEqual([]);
    expect(codes("DL12345")).toEqual([]);
    expect(codes("Flight 988")).toEqual([]);
    expect(codes("in 2025 we flew")).toEqual([]);
    expect(codes("TO 2025 ON 14")).toEqual([]);
  });

  it("takes three flights, each number once (specs/010)", () => {
    const got = parseTrip("DL1 DL2 DL1 DL3 DL3");
    expect(got.flights.map(flightCode)).toEqual(["DL1", "DL2", "DL3"]);
    expect(got.extra).toEqual([]);
  });

  it("keeps a number that flies twice when the flights are written as a list (D44)", () => {
    const through = ["UA708", "UA708", "UA564"];
    expect(codes("UA708, UA708, UA564")).toEqual(through);
    expect(codes("UA 708 then UA 708 and UA 564 on Mar 14, 2025")).toEqual(through);
    const link = parseCheckLink("?flights=UA708,UA708,UA564&date=2025-03-14");
    expect(link.flights.map(flightCode)).toEqual(through);
    expect(checkLink(link)).toBe("?flights=UA708,UA708,UA564&date=2025-03-14");
    // In a longer text the number is mostly the same flight mentioned again.
    expect(codes("Your flight DL988 is confirmed. DL988 departs at 10:45, then DL1497.")).toEqual([
      "DL988",
      "DL1497",
    ]);
  });

  it("reads one flight written as name and code as one flight", () => {
    expect(codes("Delta 988 (DL988)")).toEqual(["DL988"]);
    expect(codes("DL988 / Delta 988")).toEqual(["DL988"]);
    expect(codes("Delta 988 (DL 988) on 2025-03-14")).toEqual(["DL988"]);
    expect(codes("Delta 988 (DL988), Delta 1497")).toEqual(["DL988", "DL1497"]);
    expect(codes("DL988 (DL988), DL1497")).toEqual(["DL988", "DL1497"]);
    expect(codes("DL988 DL988")).toEqual(["DL988"]);
    expect(codes("Delta 988 (DL988), Delta 988, Delta 1497")).toEqual(["DL988", "DL988", "DL1497"]);
    expect(codes("Delta 988 (DL 988), Delta 988 (DL 988), Delta 520 (DL 520)")).toEqual([
      "DL988",
      "DL988",
      "DL520",
    ]);
  });

  it("reads a list of four in which one number flies both ways as two and two (D44)", () => {
    const got = parseTrip("DL988, DL1497, DL1497, DL990");
    expect(got.flights.map(flightCode)).toEqual(["DL988", "DL1497"]);
    expect(got.extra.map(flightCode)).toEqual(["DL1497", "DL990"]);
    // The same two flights written twice are two flights.
    const twice = parseTrip("DL988 DL1497 DL988 DL1497");
    expect([twice.flights.length, twice.extra.length]).toEqual([2, 0]);
  });

  it("reads four flights as two there and two back, and more as a trip of three (D42)", () => {
    const four = parseTrip("DL1 DL2 DL3 DL4");
    expect(four.flights.map(flightCode)).toEqual(["DL1", "DL2"]);
    expect(four.extra.map(flightCode)).toEqual(["DL3", "DL4"]);
    const six = parseTrip("DL1 DL2 DL3 DL4 DL5 DL6");
    expect(six.flights.map(flightCode)).toEqual(["DL1", "DL2", "DL3"]);
    expect(six.extra.map(flightCode)).toEqual(["DL4", "DL5", "DL6"]);
  });

  it("notes a regional operator code", () => {
    const got = parseTrip("OO 4567");
    expect(got.flights.map(flightCode)).toEqual(["OO4567"]);
    expect(got.problems.join(" ")).toMatch(/operating airline/);
  });
});

describe("dates", () => {
  it.each([
    ["2025-03-14", "2025-03-14"],
    ["3/14/2025", "2025-03-14"],
    ["03/04/2025", "2025-03-04"],
    ["Mar 14, 2025", "2025-03-14"],
    ["March 14 2025", "2025-03-14"],
    ["14 March 2025", "2025-03-14"],
    ["Friday, March 14, 2025", "2025-03-14"],
    ["Fri 14 Mar 2025", "2025-03-14"],
    ["Sept 3, 2024", "2024-09-03"],
    ["March 14th, 2025", "2025-03-14"],
  ])("reads %s", (text, iso) => {
    expect(parseTrip(`DL988 ${text}`).date).toBe(iso);
  });

  it.each([
    ["14/03/2025", /day first/],
    ["3/14/25", /two-digit year/],
    ["Fri, Mar 14", /year/],
    ["February 30, 2025", /not a date/],
    ["Mar 14, 1999", /outside the years 2000 to 2100/],
  ])("does not guess %s", (text, problem) => {
    const got = parseTrip(`DL988 ${text}`);
    expect(got.date).toBeNull();
    expect(got.problems.join(" ")).toMatch(problem);
  });

  it("uses the first date", () => {
    expect(parseTrip("DL1 2025-01-02 DL2 2025-03-04").date).toBe("2025-01-02");
  });
});

describe("the check link (FR-011)", () => {
  it("round-trips", () => {
    const q = parseTrip("DL988 DL1497 on 2025-03-14");
    const link = checkLink(q);
    expect(link).toBe("?flights=DL988,DL1497&date=2025-03-14");
    expect(parseCheckLink(link)).toEqual({ ...q, problems: [] });
  });

  it("omits a missing date", () => {
    expect(checkLink(parseTrip("DL988"))).toBe("?flights=DL988");
  });

  it("keeps two equal numbers as two flights (specs/011 FR-012)", () => {
    const link = parseCheckLink("?flights=UA708,UA708");
    expect(link.flights.map(flightCode)).toEqual(["UA708", "UA708"]);
    expect(checkLink(link)).toBe("?flights=UA708,UA708");
  });

  it("reads lower case and spaces", () => {
    expect(parseCheckLink("?flights=dl988,%20dl1497").flights.map(flightCode)).toEqual([
      "DL988",
      "DL1497",
    ]);
  });

  it("names what cannot be read", () => {
    expect(parseCheckLink("").problems.join(" ")).toMatch(/no flight numbers/);
    expect(parseCheckLink("?flights=hello").problems.join(" ")).toMatch(/hello/);
    expect(parseCheckLink("?flights=DL1&date=tomorrow").problems.join(" ")).toMatch(/tomorrow/);
    expect(parseCheckLink("?flights=DL1&date=1999-03-14").problems.join(" ")).toMatch(
      /outside the years/,
    );
    const three = parseCheckLink("?flights=DL1,DL2,DL3");
    expect(three.flights.map(flightCode)).toEqual(["DL1", "DL2", "DL3"]);
    expect(checkLink(three)).toBe("?flights=DL1,DL2,DL3");
  });
});

describe("monthFor (FR-010)", () => {
  const period = { start: "2024-07-01", end: "2025-06-30" };
  it.each([
    ["2026-03-14", "2025-03"],
    ["2026-07-01", "2024-07"],
    ["2019-06-30", "2025-06"],
    ["2028-02-29", "2025-02"],
    ["2025-03-14", null],
  ])("%s → %s", (date, month) => {
    expect(monthFor(date, period)).toBe(month);
  });
});
