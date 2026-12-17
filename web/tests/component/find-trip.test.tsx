// "Find a trip" (specs/007-route-search US1 to US4, contracts/search-ui.md). The data service
// is stood in for with responses the API itself wrote (tests/fixtures/api/).
import { cleanup, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type {
  AirportList,
  ApiRoute,
  Lookup,
  PairCoverage,
  SmallSamples,
  TwoStopLookup,
  TwoStopRoute,
} from "@contract";
import type { ApiRouteLoader, SearchApi } from "../../src/data/api";
import { memorySource, type Result, type RouteData } from "../../src/data";
import { shareText } from "../../src/search/text";
import { apiFixture, committedFiles } from "../fixtures/committed";
import { renderApp } from "../fixtures/render";

vi.mock("../../src/map/MapView", () => ({ default: () => <div data-testid="map" /> }));

const AIRPORTS = apiFixture("airports.json") as AirportList;
const LIT_BOS = apiFixture("routes/LIT-BOS.json") as ApiRoute;
const lookupFixture = (name: string) => apiFixture(`lookup/${name}.json`) as Lookup;

const routes: ApiRouteLoader = (id) =>
  Promise.resolve<Result<RouteData>>(
    id === "LIT-BOS"
      ? { ok: true, value: { route: LIT_BOS.route, airports: LIT_BOS.airports } }
      : { ok: false, error: { kind: "not_covered", file: id, detail: "", message: "not covered" } },
  );

function search(overrides: Partial<SearchApi> = {}): SearchApi & { asked: string[] } {
  const asked: string[] = [];
  return {
    asked,
    airports: () => Promise.resolve({ ok: true, value: AIRPORTS }),
    lookup: (flights, date) => {
      const name = `${flights.join(",")}${date ? `@${date}` : ""}`;
      asked.push(name);
      return Promise.resolve({ ok: true, value: lookupFixture(name) });
    },
    smallSamples: (routeId) =>
      Promise.resolve({
        ok: true,
        value: apiFixture(`small-samples/${routeId}.json`) as SmallSamples,
      }),
    pairCoverage: (origin, dest) =>
      Promise.resolve({
        ok: true,
        value: apiFixture(`coverage/${origin}-${dest}.json`) as PairCoverage,
      }),
    twoStopAirports: () =>
      Promise.resolve({ ok: true, value: apiFixture("two-stop/airports.json") as AirportList }),
    twoStopRoute: (origin, dest) =>
      Promise.resolve({
        ok: true,
        value: apiFixture(`two-stop/routes/${origin}-${dest}.json`) as TwoStopRoute,
      }),
    twoStopLookup: (flights, date) => {
      const name = `${flights.join(",")}${date ? `@${date}` : ""}`;
      asked.push(name);
      return Promise.resolve({
        ok: true,
        value: apiFixture(`two-stop/lookup/${name}.json`) as TwoStopLookup,
      });
    },
    ...overrides,
  };
}

function open(path: string, api: SearchApi | undefined = search()) {
  window.history.replaceState(null, "", path);
  renderApp(memorySource(committedFiles()), routes, api);
}

afterEach(() => {
  window.history.replaceState(null, "", "/");
});

const findTrip = () => screen.getByRole("region", { name: "Find a trip" });

async function paste(text: string) {
  const user = userEvent.setup();
  await screen.findByRole("region", { name: "Find a trip" });
  await user.click(screen.getByRole("tab", { name: "By flight numbers" }));
  await user.type(screen.getByLabelText(/Flight numbers, or text/), text);
  await user.click(screen.getByRole("button", { name: "Find" }));
  return user;
}

describe("browse by airports (US1)", () => {
  it("offers covered airports by city or code and lists a pair's itineraries", async () => {
    const user = userEvent.setup();
    open("/");
    await screen.findByRole("region", { name: "Find a trip" });
    const from = screen.getByRole("combobox", { name: "From" });
    await user.click(from);
    await user.type(from, "Little");
    const suggestions = screen.getByRole("listbox", { name: "From suggestions" });
    const option = await within(suggestions).findByRole("option", { name: /Little Rock \(LIT\)/ });
    await user.click(option);
    const to = screen.getByRole("combobox", { name: "To" });
    await user.type(to, "BOS");
    await user.keyboard("{Enter}");
    const results = await screen.findByRole("region", { name: /Little Rock \(LIT\) to Boston/ });
    const rows = within(results).getAllByRole("button");
    expect(rows).toHaveLength(LIT_BOS.route.itineraries.length);
    // The rated itinerary first, insufficient data last, never a rate for it.
    expect(rows[0]).toHaveTextContent(/worked on \d+% of \d+ days/);
    expect(rows.at(-1)).toHaveTextContent(/insufficient data/);
    expect(rows.at(-1)).not.toHaveTextContent(/\d+%/);
  });

  it("filters and says how many are hidden, and why insufficient data is", async () => {
    const user = userEvent.setup();
    open("/");
    await screen.findByRole("region", { name: "Find a trip" });
    await user.type(screen.getByRole("combobox", { name: "From" }), "LIT");
    await user.keyboard("{Enter}");
    await user.type(screen.getByRole("combobox", { name: "To" }), "BOS");
    await user.keyboard("{Enter}");
    const results = await screen.findByRole("region", { name: /to Boston/ });
    await user.selectOptions(within(results).getByLabelText("Worked on at least"), "0.5");
    expect(within(results).getByText(/the filters hide 1/)).toBeInTheDocument();
    expect(within(results).getByText(/excludes the 1 with insufficient data/)).toBeInTheDocument();
  });

  it("explains a pair with no covered itinerary", async () => {
    const user = userEvent.setup();
    open("/");
    await screen.findByRole("region", { name: "Find a trip" });
    await user.type(screen.getByRole("combobox", { name: "From" }), "LIT");
    await user.keyboard("{Enter}");
    await user.type(screen.getByRole("combobox", { name: "To" }), "Colorado");
    expect(await screen.findByText(/No one-stop itinerary from Little Rock/)).toBeInTheDocument();
    expect(
      screen.getByText(
        /when no one-stop trip between them is sold as one ticket often enough in the ticket sample, or when the flights connected on too few days to count\./,
      ),
    ).toBeInTheDocument();
  });

  it("opens a result in the explorer at its route address (FR-005)", async () => {
    const user = userEvent.setup();
    open("/");
    await screen.findByRole("region", { name: "Find a trip" });
    await user.type(screen.getByRole("combobox", { name: "From" }), "LIT");
    await user.keyboard("{Enter}");
    await user.type(screen.getByRole("combobox", { name: "To" }), "BOS");
    await user.keyboard("{Enter}");
    const results = await screen.findByRole("region", { name: /to Boston/ });
    const first = within(results).getAllByRole("button")[0];
    if (!first) throw new Error("a row");
    const id = first.getAttribute("data-itinerary");
    await user.click(first);
    await waitFor(() => {
      expect(new URL(window.location.href).searchParams.get("route")).toBe("LIT-BOS");
    });
    expect(new URL(window.location.href).searchParams.get("itinerary")).toBe(id);
  });
});

describe("browse with a date and a changed departure (review round 2)", () => {
  async function pair(user: ReturnType<typeof userEvent.setup>) {
    open("/");
    await screen.findByRole("region", { name: "Find a trip" });
    await user.type(screen.getByRole("combobox", { name: "From" }), "LIT");
    await user.keyboard("{Enter}");
    await user.type(screen.getByRole("combobox", { name: "To" }), "BOS");
    await user.keyboard("{Enter}");
    return screen.findByRole("region", { name: /to Boston/ });
  }

  it("labels a date outside the period as each row's history, not a forecast (FR-010)", async () => {
    const user = userEvent.setup();
    const results = await pair(user);
    const date = within(results).getByLabelText("Date");
    await user.type(date, "2026-03-14");
    expect(
      within(results).getByText(/history for the same month in the period, not a forecast/),
    ).toBeInTheDocument();
    expect(within(results).getAllByText(/History for March 2025:/)).toHaveLength(
      LIT_BOS.route.itineraries.length,
    );
  });

  it("a date in the period keeps the itineraries with a counted day then, and does not say they connected", async () => {
    const user = userEvent.setup();
    const results = await pair(user);
    const thin = LIT_BOS.route.itineraries.find((i) => i.result.status === "insufficient_data");
    const ok = LIT_BOS.route.itineraries.find((i) => i.result.status === "ok");
    if (!thin || !ok) throw new Error("fixture has both");
    // Day 20 of the period: the rated itinerary has a counted day, the thin one (10 days) does not.
    expect(ok.daily.day_offset).toContain(20);
    expect(thin.daily.day_offset).not.toContain(20);
    await user.type(within(results).getByLabelText("Date"), "2024-07-21");
    expect(
      within(results).getByText(
        /Only itineraries that were scheduled to connect that day, and whose day is counted, are shown\. Whether they did is not shown here/,
      ),
    ).toBeInTheDocument();
    expect(results).not.toHaveTextContent(/connected that day/);
    expect(within(results).getAllByRole("listitem")).toHaveLength(1);
  });

  it("a new departure clears an arrival it does not reach", async () => {
    const user = userEvent.setup();
    await pair(user);
    const from = screen.getByRole("combobox", { name: "From" });
    await user.clear(from);
    await user.type(from, "SJC");
    await user.keyboard("{Enter}");
    const sjc = AIRPORTS.airports.find((a) => a.code === "SJC");
    expect(sjc?.destinations).not.toContain("BOS");
    expect(screen.getByRole("combobox", { name: "To" })).toHaveValue("");
    expect(screen.queryByRole("region", { name: /to Boston/ })).toBeNull();
  });
});

describe("paste flight numbers (US2)", () => {
  it("reads the numbers and date and lists the itinerary", async () => {
    open("/");
    await paste("Delta 1565 then DL557");
    expect(await screen.findByText("Read: DL 1565, DL 557")).toBeInTheDocument();
    const found = await within(findTrip()).findAllByRole("button", { name: /LIT to LGA/ });
    expect(found.length).toBeGreaterThan(0);
    expect(window.location.pathname).toBe("/check/");
    expect(window.location.search).toBe("?flights=DL1565,DL557");
  });

  it("says a number is not in the data, with no rate", async () => {
    open("/");
    await paste("AF 3584 DL 557");
    const alert = await screen.findByText(/AF 3584 is not in the U.S. on-time data/);
    expect(alert).toHaveTextContent(/codeshare/);
    expect(findTrip()).not.toHaveTextContent(/worked on/);
  });

  it("names an unknown number once when a link has it twice (specs/011 FR-012)", async () => {
    const base = lookupFixture("AF3584,DL557");
    const unknown = { airline: "AF", number: 3584, in_data: false };
    open(
      "/check/?flights=AF3584,AF3584",
      search({
        lookup: () =>
          Promise.resolve({ ok: true, value: { ...base, flights: [unknown, unknown] } }),
      }),
    );
    expect(await screen.findAllByText(/AF 3584 is not in the U.S. on-time data/)).toHaveLength(1);
  });

  it("says two flights do not connect and lists those using either", async () => {
    open("/");
    await paste("DL4444 DL557");
    // DL4444 flies AAA-BBB in the fixture: the flights do not meet (specs/008).
    expect(await screen.findByText(/These flights do not meet/)).toBeInTheDocument();
    expect(screen.getByText("Covered itineraries that use either flight")).toBeInTheDocument();
  });

  it("labels a date outside the period as history", async () => {
    open("/");
    await paste("DL1565 DL557 March 14, 2026");
    expect(await screen.findAllByText(/History for March 2025:/)).not.toHaveLength(0);
    expect(screen.getAllByText(/Whole period: /).length).toBeGreaterThan(0);
    expect(findTrip()).not.toHaveTextContent(/will |expected|forecast/i);
  });

  it("speaks of the covered trip, not the flights, on a day without a connection", async () => {
    open("/");
    await paste("DL8001 DL8002 2025-04-27");
    expect(
      await screen.findByText(
        /^No covered one-stop itinerary with these flight numbers was scheduled to connect on Sun, Apr 27, 2025\. Whether the flights connected in another way is not known here\. The result over/,
      ),
    ).toBeInTheDocument();
    expect(findTrip()).toHaveTextContent(/This trip was not scheduled to connect on Sun, Apr 27/);
  });

  it.each([
    ["DL8002@2025-04-27", "DL8002 2025-04-27", "Add the connecting flight to narrow it."],
    ["DL1565", "DL1565", "Add the connecting flight or a date to narrow it."],
  ])("says when the list is shortened, for %s (specs/011 round 8)", async (name, text, advice) => {
    const value = { ...lookupFixture(name), total_matches: 131 };
    const shown = value.matches.length;
    open("/", search({ lookup: () => Promise.resolve({ ok: true, value }) }));
    await paste(text);
    expect(
      await screen.findByText(
        (_, e) =>
          e?.tagName === "P" &&
          e.textContent.endsWith(`Showing the ${String(shown)} most reliable. ${advice}`) &&
          e.textContent.startsWith("131 itineraries use DL"),
      ),
    ).toBeInTheDocument();
  });

  it("names the covered trip's order on a day without a connection (specs/011 round 6)", async () => {
    open("/");
    await paste("DL8002 DL8001 2025-04-27");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /^No covered one-stop itinerary with these flight numbers was scheduled to connect/,
    );
    expect(
      screen.getByText("These flights are covered in the other order; showing MCO to BOS."),
    ).toBeInTheDocument();
  });

  it("does not deny a connection when the numbers were on other flights (specs/011 round 4)", async () => {
    open("/");
    await paste("DL8101 DL8102 2025-02-17");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /^No covered one-stop itinerary with these flight numbers was scheduled to connect on Mon, Feb 17, 2025\. Whether the flights connected in another way is not known here\. The result over the whole period:$/,
    );
    expect(findTrip()).not.toHaveTextContent(/These flights were not scheduled to connect/);
    expect(findTrip()).toHaveTextContent(
      /The numbers asked for were not both on its flights that day/,
    );
  });

  it("says when a day was scheduled but is not counted (specs/011 FR-009)", async () => {
    open("/");
    await paste("DL8001 DL8002 2025-05-02");
    expect(
      await screen.findByText(/scheduled to connect on Fri, May 2, 2025, but that day is not/),
    ).toBeInTheDocument();
  });

  it("says when part of the day's trip is outside the data", async () => {
    open("/");
    await paste("DL8101 DL8102 2025-06-30");
    expect(
      await screen.findByText(/Not known for Mon, Jun 30, 2025: part of the trip is outside/),
    ).toBeInTheDocument();
  });

  it("notes swapped order", async () => {
    open("/");
    await paste("DL557 DL1565");
    expect(
      await screen.findByText(/covered in the other order; showing LIT to /),
    ).toBeInTheDocument();
  });

  it("reads four flights as a trip there and back, and offers the way back together", async () => {
    const api = search();
    open("/", api);
    const user = await paste("DL1565 DL557 DL7001 DL7002");
    expect(await screen.findByText(/Used the first two flight numbers/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "DL 7001, DL 7002" }));
    expect(await screen.findByText(/These flights do not meet/)).toBeInTheDocument();
    expect(api.asked).toEqual(["DL1565,DL557", "DL7001,DL7002"]);
  });

  it("does not look up the way back on the way there's date (D43)", async () => {
    const asked: string[] = [];
    const api = search({
      lookup: (flights, date) => {
        asked.push(`${flights.join()}@${String(date)}`);
        return Promise.resolve({ ok: true, value: lookupFixture("DL7001,DL7002") });
      },
    });
    open("/", api);
    const user = await paste("DL1565 DL557 Mar 14, 2025 DL7001 DL7002 Mar 21, 2025");
    await user.click(await screen.findByRole("button", { name: "DL 7001, DL 7002 (any date)" }));
    await waitFor(() => {
      expect(asked).toEqual(["DL1565,DL557@2025-03-14", "DL7001,DL7002@null"]);
    });
    expect(window.location.search).toBe("?flights=DL7001,DL7002");
  });

  it("says when no flight number is found", async () => {
    open("/");
    await paste("see you at the gate at 10:45");
    expect(await screen.findByText(/No flight number found/)).toBeInTheDocument();
  });
});

describe("review round 1", () => {
  it("says the itinerary was scheduled under other numbers, never that it did not", async () => {
    open("/");
    await paste("DL2565 DL557 2024-09-15");
    expect(
      await screen.findByText(
        /was scheduled to connect on Sun, Sep 15, 2024\. Whether it did that day is not shown here\. The numbers asked for were not both on its flights/,
      ),
    ).toBeInTheDocument();
    expect(findTrip()).not.toHaveTextContent(/not scheduled to connect/);
  });

  it("an outbound flight on a day without a connection is not credited to the day before", async () => {
    open("/");
    await paste("DL8002 2025-04-27");
    expect(
      await screen.findByText(
        /^No covered one-stop itinerary with this flight number was scheduled to connect on Sun, Apr 27, 2025\. The result over/,
      ),
    ).toBeInTheDocument();
  });

  it("offers only airports with covered departures in From (FR-001)", async () => {
    const user = userEvent.setup();
    open("/");
    await screen.findByRole("region", { name: "Find a trip" });
    const from = screen.getByRole("combobox", { name: "From" });
    await user.type(from, "Boston");
    const arrivalOnly = AIRPORTS.airports.find((a) => a.code === "BOS");
    expect(arrivalOnly?.destinations).toEqual([]);
    const fromList = screen.getByRole("listbox", { name: "From suggestions" });
    expect(within(fromList).queryByRole("option", { name: /Boston \(BOS\)/ })).toBeNull();
    const to = screen.getByRole("combobox", { name: "To" });
    await user.type(to, "Boston");
    const toList = screen.getByRole("listbox", { name: "To suggestions" });
    expect(
      await within(toList).findByRole("option", { name: /Boston \(BOS\)/ }),
    ).toBeInTheDocument();
  });

  it("offers Retry when the lookup is unavailable, and runs it again (FR-014)", async () => {
    let calls = 0;
    const api = search({
      lookup: () => {
        calls += 1;
        return Promise.resolve({
          ok: false,
          error: { kind: "unavailable", file: "", detail: "down" },
        });
      },
    });
    open("/", api);
    const user = await paste("DL1 DL2");
    await user.click(await screen.findByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(calls).toBe(2);
    });
  });

  it("offers Retry when the airport list is unavailable", async () => {
    let calls = 0;
    const user = userEvent.setup();
    open(
      "/",
      search({
        airports: () => {
          calls += 1;
          return Promise.resolve({
            ok: false,
            error: { kind: "unavailable", file: "", detail: "down" },
          });
        },
      }),
    );
    await screen.findByRole("region", { name: "Find a trip" });
    await user.click(screen.getByRole("combobox", { name: "From" }));
    await user.click(await screen.findByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(calls).toBe(2);
    });
  });

  it("moving on from a /check link gives the site's own address", async () => {
    const user = userEvent.setup();
    open("/check/?flights=DL1565,DL557");
    const region = await screen.findByRole("region", { name: "Find a trip" });
    const [first] = await within(region).findAllByRole("button", { name: /LIT to LGA/ });
    if (!first) throw new Error("a result");
    await user.click(first);
    await waitFor(() => {
      expect(window.location.pathname).toBe("/");
    });
    expect(new URL(window.location.href).searchParams.get("route")).toBe("LIT-LGA");
  });

  it("a /check address without flights is not a lookup", async () => {
    open("/check/?route=LIT-LGA");
    await screen.findByRole("region", { name: "Find a trip" });
    expect(screen.queryByText(/No flight number found/)).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "By airports" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });
});

describe("coverage fallbacks (specs/008)", () => {
  it("names flights that do not meet and shows each flight's own record (US1, US2)", async () => {
    open("/");
    await paste("DL7001 DL7002");
    expect(
      await screen.findByText(/These flights do not meet: DL7001 usually arrives at ATL/),
    ).toBeInTheDocument();
    const records = screen.getByRole("region", { name: "DL 7001: its own record" });
    expect(records).toHaveTextContent(/this flight’s own record, not the connection/);
    expect(records).toHaveTextContent(/arrived on time on \d+% of 40 days/);
    expect(screen.getByText(/Covered itineraries from LIT to LGA/)).toBeInTheDocument();
  });

  it("says that no connection is covered at an airport", async () => {
    open("/");
    await paste("DL7011 DL7012");
    expect(
      await screen.findByText(
        /meet at MEM, but no one-stop itinerary that connects there is covered/,
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Similar connections/)).toBeNull();
  });

  it("claims nothing about two-stop trips that use both flights (specs/011 round 5)", async () => {
    // Both pairs are part of LIT-ATL-SEA-ANC, which is covered.
    const pages = [
      ["DL8202 DL8203", /meet at SEA, but no one-stop itinerary that connects there is covered/],
      [
        "DL8201 DL8202",
        /not a covered one-stop itinerary: that trip, from LIT to SEA, is not sold/,
      ],
    ] as const;
    for (const [flights, text] of pages) {
      open("/");
      await paste(flights);
      expect(await screen.findByText(text)).toBeInTheDocument();
      cleanup();
    }
  });

  it("gives the layover limits", async () => {
    open("/");
    await paste("DL7021 DL7022");
    expect(
      await screen.findByText(
        /usual layover of 15 min, outside the analyzed limits of 30 min to 4 h/,
      ),
    ).toBeInTheDocument();
  });

  it("labels the hub figure as similar connections, not these flights (FR-006)", async () => {
    open("/");
    await paste("DL7031 DL7032");
    const pool = await screen.findByText(/Similar connections at ATL, not these flights/);
    expect(pool).toHaveTextContent(
      /reaching ATL in the morning, .* worked \d+% of the time, over 3,278 scheduled connections on 14 itineraries, Jul 2024 – Jun 2025/,
    );
    expect(pool).toHaveTextContent(/60–89 minutes/);
  });

  it("lists every leg of a number reused through the day", async () => {
    open("/");
    await paste("DL7041");
    const records = await screen.findByRole("region", { name: "DL 7041: its own record" });
    expect(within(records).getAllByRole("listitem")).toHaveLength(2);
  });

  it("gives a thin record as counts with a range, never a percentage (SC-003)", async () => {
    open("/");
    await paste("DL7051");
    const records = await screen.findByRole("region", { name: "DL 7051: its own record" });
    expect(records).toHaveTextContent(/insufficient data for a rate \(10 days/);
    expect(records).toHaveTextContent(
      /Arrived on time on \d+ of the 10 days we saw — too few days for a rate; roughly between \d+ and \d+ in 10 days/,
    );
    expect(records).not.toHaveTextContent(/\d+%/);
  });

  it("shows small samples on thin lookup matches and browse rows (US3)", async () => {
    open("/");
    await paste("DL1565 DL557");
    expect(
      (await screen.findAllByText(/Worked on \d+ of the 10 days we saw — too few days/)).length,
    ).toBeGreaterThan(0);
  });

  it("browse rows carry small samples", async () => {
    const user = userEvent.setup();
    open("/");
    await screen.findByRole("region", { name: "Find a trip" });
    await user.type(screen.getByRole("combobox", { name: "From" }), "LIT");
    await user.keyboard("{Enter}");
    await user.type(screen.getByRole("combobox", { name: "To" }), "BOS");
    await user.keyboard("{Enter}");
    const results = await screen.findByRole("region", { name: /to Boston/ });
    const thin = await within(results).findByText(/Worked on \d+ of the 10 days we saw/);
    expect(thin.closest("button")).not.toHaveTextContent(/\d+%/);
  });

  it("names the hubs serving each end of a pair with no itinerary (US4)", async () => {
    const user = userEvent.setup();
    open("/");
    await screen.findByRole("region", { name: "Find a trip" });
    await user.type(screen.getByRole("combobox", { name: "From" }), "LIT");
    await user.keyboard("{Enter}");
    await user.type(screen.getByRole("combobox", { name: "To" }), "Colorado");
    expect(
      await screen.findByText(/Covered itineraries from LIT connect at ATL, DFW, ORD/),
    ).toBeInTheDocument();
    expect(screen.getByText(/No covered one-stop itinerary arrives at COS/)).toBeInTheDocument();
  });
});

describe("coverage fallbacks, review round 1 (specs/008)", () => {
  it("says the order was reversed before giving the reason", async () => {
    open("/");
    await paste("DL7032 DL7031");
    const swapped = await screen.findByText(
      /The flights were in reverse order: DL7031 comes first/,
    );
    const reason = screen.getByText(/not a covered one-stop itinerary/);
    expect(swapped.compareDocumentPosition(reason) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it.each([
    ["DL7091 UA7092", /sold by different airlines that are not analyzed as partners/],
    ["DL7101 DL7102", /a round trip, not a one-stop itinerary/],
    ["AA7111 AS7112", /usual layover of 35 min, outside the analyzed limits of 45 min to 4 h/],
  ])("gives the builder's own rule for %s", async (text, reason) => {
    open("/");
    await paste(text);
    expect(await screen.findByText(reason)).toBeInTheDocument();
    expect(screen.queryByText(/Similar connections/)).toBeNull();
  });

  it("says a hub pool has too few similar connections", async () => {
    open("/");
    await paste("DL7081 DL7082");
    expect(
      await screen.findByText(/too few similar connections or days to give a figure/),
    ).toBeInTheDocument();
  });

  it.each([
    ["DL7061", 4, false],
    ["DL7062", 5, true],
    ["DL7063", 29, true],
  ])("a %s record of %i days has no percentage", async (number, days, counts) => {
    open("/");
    await paste(number);
    const code = `${number.slice(0, 2)} ${number.slice(2)}`;
    const records = await screen.findByRole("region", { name: `${code}: its own record` });
    expect(records).toHaveTextContent(`insufficient data for a rate (${String(days)} days`);
    expect(records).not.toHaveTextContent(/\d+%/);
    expect(records.textContent.includes("too few days for a rate")).toBe(counts);
  });

  it("a record of 30 days has a rate", async () => {
    open("/");
    await paste("DL7064");
    const records = await screen.findByRole("region", { name: "DL 7064: its own record" });
    expect(records).toHaveTextContent(/arrived on time on \d+% of 30 days/);
  });

  it("states cancellations, diversions and days without an arrival time", async () => {
    open("/");
    await paste("DL7071");
    const records = await screen.findByRole("region", { name: "DL 7071: its own record" });
    expect(records).toHaveTextContent("Cancelled on 3 days, diverted on 1 day.");
    expect(records).toHaveTextContent("2 days not counted: no arrival time was reported.");
    expect(records).toHaveTextContent(/of 38 days/);
  });

  it("links to every covered itinerary between the two airports", async () => {
    open("/");
    await paste("DL7001 DL7002");
    const link = await screen.findByRole("link", {
      name: /All 13 covered itineraries from LIT to LGA/,
    });
    expect(link).toHaveAttribute("href", "/?route=LIT-LGA");
  });

  it("links to the full list also when every alternative is shown (FR-007)", async () => {
    open("/");
    await paste("DL7031 DL7032");
    const link = await screen.findByRole("link", {
      name: /All 2 covered itineraries from LIT to BOS/,
    });
    expect(link).toHaveAttribute("href", "/?route=LIT-BOS");
  });

  it.each([
    ["HNL", "SFO", 5],
    ["SMF", "BOS", 29],
  ])("browse rows %s-%s at %i days carry counts, no percentage", async (o, d, days) => {
    const user = userEvent.setup();
    const route = apiFixture(`routes/${o}-${d}.json`) as ApiRoute;
    window.history.replaceState(null, "", "/");
    renderApp(
      memorySource(committedFiles()),
      () => Promise.resolve({ ok: true, value: { route: route.route, airports: route.airports } }),
      search(),
    );
    await screen.findByRole("region", { name: "Find a trip" });
    await user.type(screen.getByRole("combobox", { name: "From" }), o);
    await user.keyboard("{Enter}");
    await user.type(screen.getByRole("combobox", { name: "To" }), d);
    await user.keyboard("{Enter}");
    const results = await screen.findByRole("region", { name: /covered one-stop itinerar/ });
    const row = await within(results).findByText(
      new RegExp(`Worked on \\d+ of the ${String(days)} days we saw`),
    );
    expect(row.closest("button")).not.toHaveTextContent(/\d+%/);
  });

  it("offers the covered other direction for a pair with no itinerary (US4)", async () => {
    const user = userEvent.setup();
    open("/");
    await screen.findByRole("region", { name: "Find a trip" });
    await user.type(screen.getByRole("combobox", { name: "From" }), "LGA");
    await user.keyboard("{Enter}");
    await user.type(screen.getByRole("combobox", { name: "To" }), "Little Rock");
    const link = await screen.findByRole("link", { name: /Little Rock \(LIT\)/ });
    expect(link).toHaveAttribute("href", "/?route=LIT-LGA");
    const message = screen.getByText(/The other direction is covered/);
    expect(message.closest('[role="status"]')).toHaveAttribute("aria-live", "polite");
  });
});

describe("coverage fallbacks, review round 2 (specs/008)", () => {
  it("finds where flights meet on a leg that is not the most flown", async () => {
    open("/");
    await paste("DL7031 DL7041");
    expect(await screen.findByText(/These flights meet at ATL/)).toBeInTheDocument();
    expect(screen.queryByText(/do not meet/)).toBeNull();
    expect(screen.getByText(/Covered itineraries from LIT to LGA/)).toBeInTheDocument();
  });

  it("shows 10 legs of a number with the total (US2)", async () => {
    open("/");
    await paste("DL7121");
    const records = await screen.findByRole("region", { name: "DL 7121: its own record" });
    expect(within(records).getAllByRole("listitem")).toHaveLength(10);
    expect(records).toHaveTextContent("Showing 10 of the 12 legs flown under this number.");
  });

  it("says nothing about the asked day for alternatives", async () => {
    open("/check/?flights=DL7001,DL7002&date=2024-07-05");
    const heading = await screen.findByText(/Covered itineraries from LIT to LGA/);
    const list = heading.nextElementSibling;
    if (!(list instanceof HTMLElement)) throw new Error("the alternatives list");
    expect(list).not.toHaveTextContent(/scheduled to connect|numbers asked for/);
  });

  it("labels alternatives' month history outside the period, not as a forecast", async () => {
    open("/check/?flights=DL7001,DL7002&date=2026-03-14");
    const heading = await screen.findByText(/Covered itineraries from LIT to LGA/);
    const list = heading.nextElementSibling;
    if (!(list instanceof HTMLElement)) throw new Error("the alternatives list");
    expect(list).toHaveTextContent(/Whole period: /);
    expect(list).toHaveTextContent(/History for March 2025/);
    // Records stay full-period, labelled with the period.
    const records = screen.getByRole("region", { name: "DL 7001: its own record" });
    expect(records).toHaveTextContent(/Jul 2024 – Jun 2025/);
  });
});

describe("coverage fallbacks, review round 3 (specs/008)", () => {
  it("says the second flight leaves before the first arrives", async () => {
    open("/");
    await paste("DL7131 DL7132");
    expect(
      await screen.findByText(
        /DL7132 leaves ATL at 10:25 am, 3 h 29 min before DL7131 arrives at 1:54 pm/,
      ),
    ).toBeInTheDocument();
    expect(findTrip()).not.toHaveTextContent(/usual layover/);
  });

  it("says which legs were compared and how often they were flown", async () => {
    open("/");
    await paste("DL7101 DL7102");
    expect(await screen.findByText(/DL7102 flies back from ATL to LIT/)).toBeInTheDocument();
    expect(
      screen.getByText(
        /Compared: DL7101 from LIT to ATL \(scheduled on 40 days\) and DL7102 from ATL to LIT \(scheduled on 40 days\)/,
      ),
    ).toBeInTheDocument();
  });

  it.each([
    ["DL7001 DL7002", "only alternatives"],
    ["DL7031 DL7032", "a hub figure"],
  ])("defines “worked” for %s (%s)", async (text) => {
    open("/");
    await paste(text);
    await screen.findByText("Each flight’s own record");
    expect(within(findTrip()).getByText("What “worked” means")).toBeInTheDocument();
  });

  it("defines “on time”, cancelled and diverted days included (FR-002)", async () => {
    open("/");
    await paste("DL7071");
    await screen.findByText("What “on time” means");
    expect(
      screen.getByText(
        /less than 15 minutes after its scheduled arrival.*cancelled or diverted count as not on time/,
      ),
    ).toBeInTheDocument();
  });

  it.each([
    ["COS", 4, /insufficient data \(4 days/],
    ["SAT", 30, /worked on 80% of 30 days/],
  ])("a browse row from %s at %i days has no small-sample line", async (o, _days, label) => {
    const user = userEvent.setup();
    const route = apiFixture(`routes/${o}-SFO.json`) as ApiRoute;
    window.history.replaceState(null, "", "/");
    renderApp(
      memorySource(committedFiles()),
      () => Promise.resolve({ ok: true, value: { route: route.route, airports: route.airports } }),
      search(),
    );
    await screen.findByRole("region", { name: "Find a trip" });
    await user.type(screen.getByRole("combobox", { name: "From" }), o);
    await user.keyboard("{Enter}");
    await user.type(screen.getByRole("combobox", { name: "To" }), "SFO");
    await user.keyboard("{Enter}");
    const results = await screen.findByRole("region", { name: /covered one-stop itinerar/ });
    const row = within(results).getByRole("listitem");
    expect(row).toHaveTextContent(label);
    expect(row).not.toHaveTextContent(/days we saw/);
  });
});

describe("coverage fallbacks, review round 5 (specs/008)", () => {
  it("shows no outcome counts below 5 days, cancellations included (FR-008)", async () => {
    open("/");
    await paste("DL7151");
    const records = await screen.findByRole("region", { name: "DL 7151: its own record" });
    expect(records).toHaveTextContent("insufficient data for a rate (4 days");
    expect(records).not.toHaveTextContent(/ancelled|iverted|on time/);
  });

  it("counts cancellations within the labelled small sample from 5 days", async () => {
    open("/");
    await paste("DL7152");
    const records = await screen.findByRole("region", { name: "DL 7152: its own record" });
    expect(records).toHaveTextContent(/too few days for a rate; roughly between/);
    expect(records).toHaveTextContent("Cancelled on 1 day, diverted on 0 days.");
  });

  it("shows the record of the leg it compared when a number flies many", async () => {
    open("/");
    await paste("DL7141 DL7142");
    expect(await screen.findByText(/Compared: DL7141 from LIT to ATL/)).toBeInTheDocument();
    const records = screen.getByRole("region", { name: "DL 7141: its own record" });
    expect(records).toHaveTextContent("LIT 5:00 pm → ATL 6:20 pm");
    expect(within(records).getAllByRole("listitem")).toHaveLength(10);
  });
});

describe("found by reading the real page (specs/008)", () => {
  it("never says a number flew 0% of the days it was matched on", () => {
    expect(shareText(0.004)).toBe("under 1%");
    expect(shareText(0.005)).toBe("1%");
    expect(shareText(1)).toBe("100%");
  });

  it.each(["DL1565", "DL4444 DL557"])(
    "puts the flights' own records above the long list for %s",
    async (text) => {
      open("/");
      await paste(text);
      const records = await screen.findByText("Each flight’s own record");
      const list = screen.getByText(/^Covered itineraries that use (DL 1565|either flight)$/);
      expect(records.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    },
  );
});

describe("airport messages, review round 6 (specs/008)", () => {
  it("says nothing about matches while the airport list is loading", async () => {
    const user = userEvent.setup();
    open("/", search({ airports: () => new Promise(() => undefined) }));
    await screen.findByRole("region", { name: "Find a trip" });
    await user.type(screen.getByRole("combobox", { name: "To" }), "Boston");
    await user.type(screen.getByRole("combobox", { name: "From" }), "Little Rock");
    expect(screen.queryByText(/matches/)).toBeNull();
  });

  it("says when no departure airport matches", async () => {
    const user = userEvent.setup();
    open("/");
    await screen.findByRole("region", { name: "Find a trip" });
    await user.type(screen.getByRole("combobox", { name: "From" }), "Nowhere");
    expect(
      await screen.findByText(/No airport with covered departures matches “Nowhere”/),
    ).toBeInTheDocument();
  });
});

describe("the /check link (US3)", () => {
  it("runs the lookup from the address", async () => {
    const api = search();
    open("/check/?flights=DL1565,DL557&date=2026-03-14", api);
    expect(await screen.findAllByText(/History for March 2025:/)).not.toHaveLength(0);
    expect(api.asked).toEqual(["DL1565,DL557@2026-03-14"]);
    expect(screen.getByRole("tab", { name: "By flight numbers" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });

  it("says what could not be read", async () => {
    open("/check/?flights=hello");
    expect(await screen.findByText(/"hello" is not a flight number/)).toBeInTheDocument();
    expect(screen.getByText(/No flight number found/)).toBeInTheDocument();
  });
});

describe("without the data service (US4)", () => {
  it("searches the example routes from the static files", async () => {
    window.history.replaceState(null, "", "/");
    renderApp(memorySource(committedFiles()));
    const files = committedFiles();
    const lit = files["routes/LIT-LGA.json"] as {
      itineraries: { find: { legs: { flight_number: string }[] } }[];
    };
    const legs = lit.itineraries[0]?.find.legs.map((l) => l.flight_number) ?? [];
    await paste(legs.join(" "));
    expect(await screen.findByText("Example routes (always available)")).toBeInTheDocument();
    expect(screen.getByText(/Only the example routes can be searched here/)).toBeInTheDocument();
  });

  it("falls back to the examples when the service is unavailable", async () => {
    const api = search({
      lookup: () =>
        Promise.resolve({ ok: false, error: { kind: "unavailable", file: "", detail: "down" } }),
    });
    open("/", api);
    await paste("DL1 DL2");
    expect(await screen.findByText(/Search is unavailable right now/)).toBeInTheDocument();
    expect(screen.getByText(/not on one of the example routes/)).toBeInTheDocument();
  });

  it("says the service is waking", async () => {
    const api = search({
      lookup: (_f, _d, onWaking) => {
        onWaking?.();
        return new Promise(() => undefined);
      },
    });
    open("/", api);
    await paste("DL1565 DL557");
    expect(await screen.findByText(/Waking the data service/)).toBeInTheDocument();
  });
});

async function choose(from: string, to: string) {
  const user = userEvent.setup();
  await screen.findByRole("region", { name: "Find a trip" });
  await user.type(screen.getByRole("combobox", { name: "From" }), from);
  const fromList = screen.getByRole("listbox", { name: "From suggestions" });
  await within(fromList).findAllByRole("option");
  await user.keyboard("{Enter}");
  await user.type(screen.getByRole("combobox", { name: "To" }), to);
  const toList = screen.getByRole("listbox", { name: "To suggestions" });
  await within(toList).findAllByRole("option");
  await user.keyboard("{Enter}");
  return user;
}

describe("trips with two stops (specs/010)", () => {
  it("shows how often the whole trip worked, and which connection failed (US1)", async () => {
    const api = search();
    open("/", api);
    await paste("DL 8201, DL 8202, DL 8203");
    const region = findTrip();
    expect(await within(region).findByText("LIT to ANC: Delta via ATL and SEA")).toBeVisible();
    // Hand-counted: 357 of 363 days (api/tests/fixtures/two_stop.py).
    expect(
      within(region).getByText("the whole trip worked on 98% of 363 days, Jul 2024 – Jun 2025"),
    ).toBeVisible();
    expect(region).toHaveTextContent(/Layovers: 1 h at ATL, 1 h 30 min at SEA/);
    // 30 minutes to connect and 15 for boarding.
    expect(region).toHaveTextContent(
      /the connection at ATL \(1 h on schedule, 45 min needed\) failed on 3 days/,
    );
    expect(region).toHaveTextContent(
      /the connection at SEA \(1 h 30 min on schedule, 45 min needed\) failed on 3 more days, when the one at ATL had worked/,
    );
    expect(region).toHaveTextContent(
      /These include 3 days with a cancelled flight and 1 day with a diverted flight\./,
    );
    expect(region).toHaveTextContent(/1 more day not counted/);
    expect(within(region).getByText(/What “the whole trip worked” means/)).toBeVisible();
    expect(screen.getByRole("region", { name: "DL 8202: its own record" })).toBeInTheDocument();
    expect(api.asked).toEqual(["DL8201,DL8202,DL8203"]);
    expect(window.location.search).toBe("?flights=DL8201,DL8202,DL8203");
  });

  it("says when the flights are flown in another order", async () => {
    open("/check/?flights=DL8203,DL8202,DL8201");
    expect(
      await screen.findByText(
        "These flights are covered in another order: DL8201, DL8202, DL8203.",
      ),
    ).toBeVisible();
  });

  it("keeps the day and the numbers apart, and labels history as history", async () => {
    open("/");
    const user = await paste("DL8201 DL8202 DL8203 2024-07-12");
    expect(
      await screen.findByText(
        /This trip was scheduled to connect on Fri, Jul 12, 2024\..* The numbers asked for were not all/,
      ),
    ).toBeVisible();
    const box = screen.getByLabelText(/Flight numbers, or text/);
    await user.clear(box);
    await user.type(box, "DL8201 DL8202 DL8203 2024-07-08");
    await user.click(screen.getByRole("button", { name: "Find" }));
    expect(
      await screen.findByText(
        /^No covered trip with two stops with these flight numbers was scheduled to connect on Mon, Jul 8, 2024\. Whether the flights connected in another way is not known here\. The result over/,
      ),
    ).toBeVisible();
    expect(findTrip()).not.toHaveTextContent(/These flights were not scheduled to connect/);
    await user.clear(box);
    await user.type(box, "DL8201 DL8202 DL8203 2026-03-14");
    await user.click(screen.getByRole("button", { name: "Find" }));
    expect(
      await screen.findByText("History for March 2025: worked on 100% of 31 days."),
    ).toBeVisible();
    expect(findTrip()).not.toHaveTextContent(/will |expected|forecast/i);
  });

  it("does not say that a trip worked on a day on which it failed", async () => {
    open("/");
    await paste("DL8201 DL8202 DL8203 2024-07-01"); // connected on schedule, and missed
    expect(
      await screen.findByText(
        "This trip was scheduled to connect on Mon, Jul 1, 2024. Whether it did that day is not shown here.",
      ),
    ).toBeVisible();
    expect(findTrip()).not.toHaveTextContent(/flights connected on/);
  });

  it("never combines two connections: no figure, and each one as its own lookup (FR-004)", async () => {
    const api = search({
      lookup: () => Promise.resolve({ ok: true, value: lookupFixture("DL7001,DL7002") }),
    });
    open("/", api);
    const user = await paste("DL8201 DL8212 DL8203");
    expect(await screen.findByText(/together they are not a covered trip/)).toBeVisible();
    expect(findTrip()).not.toHaveTextContent(/worked on/);
    expect(screen.getByRole("region", { name: "DL 8212: its own record" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "DL 8212 and DL 8203" }));
    await waitFor(() => {
      expect(window.location.search).toBe("?flights=DL8212,DL8203");
    });
  });

  it("names the number that is not in the data", async () => {
    open("/");
    await paste("DL8201 DL9999 DL8203");
    expect(await screen.findByText(/DL 9999 is not in the U.S. on-time data/)).toBeVisible();
    expect(findTrip()).not.toHaveTextContent(/DL 8201 is not in/);
  });

  it("gives no rate for too few days", async () => {
    open("/");
    await paste("DL8231 DL8232 DL8233");
    expect(
      await screen.findByText("insufficient data (25 days, Jul 2024 – Jun 2025)"),
    ).toBeVisible();
    // Below the minimum no outcome is shown, not even a count of failures (constitution I).
    expect(findTrip()).not.toHaveTextContent(/This connection alone|failed on|cancelled flight/);
  });

  it("gives no rate for the date's month when the whole trip has too few days", async () => {
    open("/");
    await paste("DL8231 DL8232 DL8233 2026-07-14");
    expect(await screen.findByText(/^History for July 2024: insufficient data/)).toBeVisible();
    expect(findTrip()).not.toHaveTextContent(/worked on \d+%/);
  });

  it("shows nothing about two stops for a pair without such trips (US2)", async () => {
    const asked = vi.fn();
    open("/", search({ twoStopRoute: asked }));
    await choose("Little Rock", "Bos");
    const list = await screen.findByRole("region", { name: /Little Rock \(LIT\) to Boston/ });
    expect(list).toBeVisible();
    expect(asked).not.toHaveBeenCalled();
    expect(screen.queryByRole("region", { name: /two stops/ })).toBeNull();
  });

  it("does not say that flights did not connect when that is not known", async () => {
    open("/");
    const user = await paste("DL8201 DL8202 DL8203 2024-07-07");
    expect(
      await screen.findByText(
        /was scheduled to connect on Sun, Jul 7, 2024, but that day is not counted: a flight’s recorded times are missing or inconsistent/,
      ),
    ).toBeVisible();
    const box = screen.getByLabelText(/Flight numbers, or text/);
    await user.clear(box);
    await user.type(box, "DL8231 DL8232 DL8233 2025-06-30");
    await user.click(screen.getByRole("button", { name: "Find" }));
    expect(
      await screen.findByText(
        "Not known for Mon, Jun 30, 2025: part of the trip is outside the data period.",
      ),
    ).toBeVisible();
    expect(findTrip()).not.toHaveTextContent(/not scheduled to connect/);
  });

  it("does not say that there were no flights in a month without counted days", async () => {
    open("/");
    // These flights are daily; from August on their actual times are missing.
    await paste("DL8231 DL8232 DL8233 2026-03-14");
    expect(await screen.findByText("History for March 2025: no days counted.")).toBeVisible();
    const march = screen.getByRole("row", { name: /March 2025/, hidden: true });
    expect(march).toHaveTextContent("March 2025no days counted0");
    // July has 25 days, but the trip is below the minimum sample: no outcome anywhere.
    const july = screen.getByRole("row", { name: /July 2024/, hidden: true });
    expect(july).toHaveTextContent("July 2024insufficient data25");
    // The last flight leaves after midnight.
    expect(findTrip()).toHaveTextContent(/6:00 pm to 2:30 am \+1 day, local times/);
    expect(findTrip()).not.toHaveTextContent(/no flights|did not operate/);
    expect(findTrip()).toHaveTextContent(
      /days? not counted: a flight’s recorded times are missing or inconsistent\./,
    );
  });

  it("keeps the date for the first connection only (D43)", async () => {
    const asked: string[] = [];
    open(
      "/",
      search({
        twoStopLookup: () =>
          Promise.resolve({
            ok: true,
            value: {
              ...(apiFixture("two-stop/lookup/DL8201,DL8212,DL8203.json") as TwoStopLookup),
              date: "2025-03-14",
              date_in_period: true,
            },
          }),
        lookup: (flights, date) => {
          asked.push(`${flights.join()}@${String(date)}`);
          return Promise.resolve({ ok: true, value: lookupFixture("DL7001,DL7002") });
        },
      }),
    );
    const user = await paste("DL8201 DL8212 DL8203 2025-03-14");
    await user.click(await screen.findByRole("button", { name: "DL 8212 and DL 8203 (any date)" }));
    await waitFor(() => {
      expect(asked).toEqual(["DL8212,DL8203@null"]);
    });
  });

  it("says that the data service is waking while a pair's trips load", async () => {
    open(
      "/",
      search({
        twoStopRoute: (_origin, _dest, onWaking) => {
          onWaking?.();
          return new Promise(() => undefined);
        },
      }),
    );
    await choose("Little Rock", "Anchorage");
    expect(await screen.findByText(/Trips with two stops: waking the data service/)).toBeVisible();
  });

  it("says that the examples have no such trips, and Retry asks again", async () => {
    let calls = 0;
    open(
      "/",
      search({
        twoStopLookup: () => {
          calls += 1;
          return Promise.resolve({
            ok: false,
            error: { kind: "unavailable", file: "", detail: "down" },
          });
        },
      }),
    );
    const user = await paste("DL8201 DL8202 DL8203");
    expect(
      await screen.findByText(/the example routes have no trips with two stops/),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(calls).toBe(2);
    });
  });

  it("lists two-stop trips after the one-stop list, under their own heading (US2, FR-013)", async () => {
    const lga = apiFixture("routes/LIT-LGA.json") as ApiRoute;
    window.history.replaceState(null, "", "/");
    renderApp(
      memorySource(committedFiles()),
      () => Promise.resolve({ ok: true, value: { route: lga.route, airports: lga.airports } }),
      search(),
    );
    await choose("Little Rock", "LGA");
    const trips = await screen.findByRole("region", {
      name: "LIT to LGA: 2 covered trips with two stops",
    });
    expect(trips).toHaveTextContent(/The choices above narrow the one-stop list only/);
    const oneStop = screen.getByRole("region", { name: /covered one-stop itineraries/ });
    expect(oneStop.compareDocumentPosition(trips) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(oneStop).queryByText(/whole trip/)).toBeNull();
    const rates = within(trips).getAllByText(/^the whole trip worked on/);
    expect(rates.map((r) => /\d+%/.exec(r.textContent)?.[0])).toEqual(["100%", "80%"]);
  });

  it("offers an airport only two-stop trips serve, and lists its trips (FR-009)", async () => {
    open("/");
    await choose("Little Rock", "Anchorage");
    expect(
      await screen.findByText(/No one-stop itinerary from Little Rock \(LIT\) to Anchorage/),
    ).toBeVisible();
    const trips = await screen.findByRole("region", {
      name: "LIT to ANC: 1 covered trip with two stops",
    });
    expect(trips).not.toHaveTextContent(/The choices above/);
    expect(trips).not.toHaveTextContent(/most reliable/);
  });

  it("counts the arrivals reached only with two stops", async () => {
    const user = userEvent.setup();
    open("/");
    await screen.findByRole("region", { name: "Find a trip" });
    await user.type(screen.getByRole("combobox", { name: "From" }), "Little Rock");
    await within(screen.getByRole("listbox", { name: "From suggestions" })).findAllByRole("option");
    await user.keyboard("{Enter}");
    expect(await screen.findByText(/, and 1 more only a trip with two stops\./)).toBeVisible();
  });

  it("keeps one-stop browsing when the two-stop lists are not there", async () => {
    const missing = () =>
      Promise.resolve({
        ok: false as const,
        error: { kind: "unavailable" as const, file: "", detail: "HTTP 404" },
      });
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    open("/", search({ twoStopAirports: missing, twoStopRoute: missing }));
    await choose("Little Rock", "Bos");
    expect(
      await screen.findByRole("region", { name: /Little Rock \(LIT\) to Boston/ }),
    ).toBeVisible();
    vi.restoreAllMocks();
  });

  it("says when the airports of two-stop trips are missing, and Retry brings them", async () => {
    let calls = 0;
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const good = search();
    open(
      "/",
      search({
        twoStopAirports: () => {
          calls += 1;
          return calls === 1 || !good.twoStopAirports
            ? Promise.resolve({
                ok: false,
                error: { kind: "unavailable", file: "", detail: "HTTP 429" },
              })
            : good.twoStopAirports();
        },
      }),
    );
    const user = userEvent.setup();
    await screen.findByRole("region", { name: "Find a trip" });
    await user.type(screen.getByRole("combobox", { name: "From" }), "Little Rock");
    await within(screen.getByRole("listbox", { name: "From suggestions" })).findAllByRole("option");
    await user.keyboard("{Enter}");
    expect(
      await screen.findByText(/Trips with two stops could not be loaded, so only/),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Retry" }));
    // The airport chosen before now knows its two-stop arrivals.
    expect(await screen.findByText(/, and 1 more only a trip with two stops\./)).toBeVisible();
    expect(screen.queryByText(/could not be loaded/)).toBeNull();
    vi.restoreAllMocks();
  });

  it("looks up and shows a trip in which one number flies twice (D44)", async () => {
    const asked: string[] = [];
    const base = apiFixture("two-stop/lookup/DL8201,DL8202,DL8203.json") as TwoStopLookup;
    const [first, second, third] = base.records;
    if (!first || !second || !third) throw new Error("three records");
    open(
      "/",
      search({
        twoStopLookup: (flights) => {
          asked.push(flights.join());
          // DL8201 flies both the first and the second leg.
          return Promise.resolve({
            ok: true,
            value: {
              ...base,
              flights: [first.flight, first.flight, third.flight],
              records: [first, { ...second, flight: first.flight }, third],
            },
          });
        },
      }),
    );
    await paste("DL8201, DL8201, DL8203");
    const record = await screen.findByRole("region", { name: "DL 8201: its own record" });
    expect(record).toHaveTextContent(/LIT .* ATL/);
    expect(record).toHaveTextContent(/ATL .* SEA/);
    expect(asked).toEqual(["DL8201,DL8201,DL8203"]);
  });

  it("offers Retry when a pair's two-stop trips cannot be loaded", async () => {
    let calls = 0;
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    open(
      "/",
      search({
        twoStopRoute: () => {
          calls += 1;
          return Promise.resolve({
            ok: false,
            error: { kind: "unavailable", file: "", detail: "down" },
          });
        },
      }),
    );
    const user = await choose("Little Rock", "Anchorage");
    expect(await screen.findByText("Trips with two stops could not be loaded.")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(calls).toBe(2);
    });
    vi.restoreAllMocks();
  });
});
