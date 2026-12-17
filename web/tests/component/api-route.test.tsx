// A route outside the showcase, from the API (specs/006 US1, US3; contracts/data-access.md).
// The API loader is stood in for with responses the API itself wrote (tests/fixtures/api/).
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ApiRoute } from "@contract";
import type { ApiRouteLoader } from "../../src/data/api";
import { memorySource, type Result, type RouteData } from "../../src/data";
import { apiFixture, committedFiles } from "../fixtures/committed";
import { renderApp } from "../fixtures/render";

vi.mock("../../src/map/MapView", () => ({ default: () => <div data-testid="map" /> }));

const LIT_BOS = apiFixture("routes/LIT-BOS.json") as ApiRoute;
const ready: Result<RouteData> = {
  ok: true,
  value: { route: LIT_BOS.route, airports: LIT_BOS.airports },
};

function open(search: string, api: ApiRouteLoader) {
  window.history.replaceState(null, "", `/${search}`);
  renderApp(memorySource(committedFiles()), api);
}

afterEach(() => {
  window.history.replaceState(null, "", "/");
});

describe("a route from the API (US1)", () => {
  it("shows every itinerary with the same views as a showcase route", async () => {
    open("?route=LIT-BOS", () => Promise.resolve(ready));
    const list = await screen.findByRole("region", { name: /Itineraries, by departure time/ });
    expect(within(list).getAllByRole("button")).toHaveLength(LIT_BOS.route.itineraries.length);
    expect(
      screen.getByRole("heading", { name: "Little Rock (LIT) to Boston (BOS)" }),
    ).toBeVisible();
    expect(screen.getByRole("region", { name: "Timeline" })).toBeInTheDocument();
    const picker = screen.getByLabelText("Route");
    expect(picker).toHaveValue("LIT-BOS");
    expect(within(picker).getByRole("option", { name: /from the address/ })).toBeInTheDocument();
  });

  it("shows insufficient data with counts and no rate for a thin itinerary", async () => {
    const user = userEvent.setup();
    open("?route=LIT-BOS", () => Promise.resolve(ready));
    const list = await screen.findByRole("region", { name: /Itineraries, by departure time/ });
    const thin = LIT_BOS.route.itineraries.find((i) => i.result.status === "insufficient_data");
    if (!thin) throw new Error("fixture has a thin itinerary");
    const card = list.querySelector(`[data-itinerary="${CSS.escape(thin.itinerary_id)}"]`);
    if (!(card instanceof HTMLElement)) throw new Error("no card");
    expect(card).toHaveTextContent(/insufficient data/i);
    expect(card).not.toHaveTextContent(/\d+%/);
    await user.click(card);
    expect(await screen.findByRole("article")).not.toHaveTextContent(/worked on \d+%/);
  });

  it("offers the covered direction", async () => {
    const user = userEvent.setup();
    const api = vi.fn<ApiRouteLoader>(() =>
      Promise.resolve({
        ok: false,
        error: {
          kind: "reverse_covered",
          file: "/v1/routes/LGA-LIT",
          detail: "x",
          reverseRouteId: "LIT-LGA",
        },
      }),
    );
    open("?route=LGA-LIT", api);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Only the other direction has covered one-stop itineraries");
    await user.click(within(alert).getByRole("button", { name: "Open LIT to LGA" }));
    await screen.findByRole("region", { name: /Itineraries/ });
    // LIT-LGA is the landing route, whose address is the default (empty) one.
    expect(window.location.search).toBe("");
    expect(screen.getByLabelText("Route")).toHaveValue("LIT-LGA");
  });

  it("says not covered with the service's message, which names the period", async () => {
    open("?route=SEA-MIA", () =>
      Promise.resolve({
        ok: false,
        error: {
          kind: "not_covered",
          file: "/v1/routes/SEA-MIA",
          detail: "x",
          message:
            "No one-stop itinerary on this route is covered in the data period (July 2024 to June 2025).",
        },
      }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("July 2024 to June 2025");
  });
});

describe("while the data service sleeps or fails (US3)", () => {
  it("announces waking, then shows the route when it answers, without a reload", async () => {
    let answer: (r: Result<RouteData>) => void = () => undefined;
    open("?route=LIT-BOS", (_id, onWaking) => {
      onWaking?.();
      return new Promise((resolve) => {
        answer = resolve;
      });
    });
    const status = await screen.findByText(/Waking the data service/);
    expect(status.closest("[role=status]")).toHaveAttribute("aria-live", "polite");
    expect(document.body).not.toHaveTextContent(/worked on \d+%/);
    answer(ready);
    await screen.findByRole("region", { name: /Itineraries, by departure time/ });
    expect(screen.queryByText(/Waking the data service/)).toBeNull();
  });

  it("says unavailable, and Retry asks again", async () => {
    const user = userEvent.setup();
    const results: Result<RouteData>[] = [
      { ok: false, error: { kind: "unavailable", file: "x", detail: "timeout" } },
      ready,
    ];
    const api = vi.fn<ApiRouteLoader>(() => Promise.resolve(results.shift() ?? ready));
    open("?route=LIT-BOS", api);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("This route is unavailable right now");
    expect(alert).not.toHaveTextContent(/\d+%/);
    await user.click(within(alert).getByRole("button", { name: "Retry" }));
    await screen.findByRole("region", { name: /Itineraries, by departure time/ });
    await waitFor(() => {
      expect(api).toHaveBeenCalledTimes(2);
    });
  });

  it("treats another data version as unavailable (FR-012)", async () => {
    open("?route=LIT-BOS", () =>
      Promise.resolve({
        ok: false,
        error: { kind: "version_mismatch", file: "x", detail: "other version" },
      }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("unavailable right now");
  });

  it("shows a showcase route from its file even while the API never answers (FR-016)", async () => {
    const api = vi.fn<ApiRouteLoader>(() => new Promise(() => undefined));
    open("?route=LIT-LGA", api);
    const list = await screen.findByRole("region", { name: /Itineraries, by departure time/ });
    expect(within(list).getAllByRole("button")).toHaveLength(12);
    expect(screen.queryByText(/Waking the data service/)).toBeNull();
  });
});

describe("a showcase route's complete list from the API (FR-004, review round 1)", () => {
  const FULL = apiFixture("routes/LIT-LGA.json") as ApiRoute;

  it("adds the itineraries its file leaves out, with every shown value unchanged", async () => {
    open("?route=LIT-LGA", () =>
      Promise.resolve({ ok: true, value: { route: FULL.route, airports: FULL.airports } }),
    );
    const list = await screen.findByRole("region", { name: /Itineraries, by departure time/ });
    await waitFor(() => {
      expect(within(list).getAllByRole("button")).toHaveLength(FULL.route.itineraries.length);
    });
    expect(FULL.route.itineraries.length).toBeGreaterThan(12);
    expect(screen.getByText(/13 one-stop itineraries/)).toBeInTheDocument();
  });

  it("opens by address an itinerary only the API's list has (SC-001)", async () => {
    const extra = FULL.route.itineraries.find((i) => i.itinerary_id.includes("SYNTHETIC-EXTRA"));
    if (!extra) throw new Error("fixture has the extra itinerary");
    let answer: (r: Result<RouteData>) => void = () => undefined;
    open(
      `?route=LIT-LGA&itinerary=${encodeURIComponent(extra.itinerary_id)}`,
      () =>
        new Promise((resolve) => {
          answer = resolve;
        }),
    );
    await screen.findByRole("region", { name: /Itineraries, by departure time/ });
    expect(screen.queryByText(/linked example was not found/)).toBeNull();
    answer({ ok: true, value: { route: FULL.route, airports: FULL.airports } });
    expect(await screen.findByRole("article")).toBeInTheDocument();
    expect(window.location.search).toContain("SYNTHETIC-EXTRA");
    expect(screen.queryByText(/linked example was not found/)).toBeNull();
  });

  it("falls back, with the note, when the API cannot supply a linked itinerary", async () => {
    open("?route=LIT-LGA&itinerary=LIT-ATL-LGA%3ANOPE", () =>
      Promise.resolve({ ok: false, error: { kind: "unavailable", file: "x", detail: "x" } }),
    );
    expect(await screen.findByText(/linked example was not found/)).toBeInTheDocument();
  });

  it("keeps the file's list when the API fails or disagrees", async () => {
    const changed = structuredClone(FULL.route);
    const [first] = changed.itineraries;
    if (!first) throw new Error("fixture");
    first.result = { ...first.result, count_feasible: first.result.count_feasible - 1 };
    for (const answer of [
      { ok: false as const, error: { kind: "unavailable" as const, file: "x", detail: "x" } },
      { ok: true as const, value: { route: changed, airports: FULL.airports } },
    ]) {
      window.history.replaceState(null, "", "/?route=LIT-LGA");
      const { unmount } = renderApp(memorySource(committedFiles()), () => Promise.resolve(answer));
      const list = await screen.findByRole("region", { name: /Itineraries, by departure time/ });
      await new Promise((r) => setTimeout(r, 50));
      expect(within(list).getAllByRole("button")).toHaveLength(12);
      unmount();
    }
  });
});
