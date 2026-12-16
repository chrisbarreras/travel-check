// "Find a trip" (specs/007-route-search US1 to US4, contracts/search-ui.md). The data service
// is stood in for with responses the API itself wrote (tests/fixtures/api/).
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { AirportList, ApiRoute, Lookup } from "@contract";
import type { ApiRouteLoader, SearchApi } from "../../src/data/api";
import { memorySource, type Result, type RouteData } from "../../src/data";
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
    expect(screen.getByText(/connected on too few days/)).toBeInTheDocument();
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

  it("says two flights do not connect and lists those using either", async () => {
    open("/");
    await paste("DL4444 DL557");
    expect(await screen.findByText(/do not form a covered one-stop itinerary/)).toBeInTheDocument();
    expect(screen.getByText("Covered itineraries that use either flight")).toBeInTheDocument();
  });

  it("labels a date outside the period as history", async () => {
    open("/");
    await paste("DL1565 DL557 March 14, 2026");
    expect(await screen.findAllByText(/History for March 2025:/)).not.toHaveLength(0);
    expect(screen.getAllByText(/Whole period: /).length).toBeGreaterThan(0);
    expect(findTrip()).not.toHaveTextContent(/will |expected|forecast/i);
  });

  it("says when the flights did not connect that day", async () => {
    open("/");
    await paste("DL8001 DL8002 2025-04-27");
    expect(await screen.findByText(/did not connect on Sun, Apr 27, 2025/)).toBeInTheDocument();
  });

  it("notes swapped order", async () => {
    open("/");
    await paste("DL557 DL1565");
    expect(await screen.findByText(/reverse order/)).toBeInTheDocument();
  });

  it("uses the first two numbers and offers the rest", async () => {
    open("/");
    await paste("DL1565 DL557 UA12");
    expect(await screen.findByText(/Used the first two flight numbers/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "UA 12" })).toBeInTheDocument();
  });

  it("says when no flight number is found", async () => {
    open("/");
    await paste("see you at the gate at 10:45");
    expect(await screen.findByText(/No flight number found/)).toBeInTheDocument();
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
