// The page's parts of the installable app (specs/009-installable-app contracts/ui.md).
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Lookup } from "@contract";
import { listenForInstall } from "../../src/app/install";
import { takeSharedText } from "../../src/app/share";
import { memorySource, type Result, type RouteData } from "../../src/data";
import type { ApiRouteLoader, SearchApi } from "../../src/data/api";
import { apiFixture, committedFiles } from "../fixtures/committed";
import { renderApp } from "../fixtures/render";

const OFFLINE = { ok: false, error: { kind: "offline", file: "", detail: "" } } as const;
const offlineRoutes: ApiRouteLoader = () => Promise.resolve<Result<RouteData>>(OFFLINE);
const offlineSearch: SearchApi = {
  airports: () => Promise.resolve(OFFLINE),
  lookup: () => Promise.resolve(OFFLINE),
};

let online = true;
function setOnline(value: boolean) {
  online = value;
  act(() => {
    window.dispatchEvent(new Event(value ? "online" : "offline"));
  });
}
/** Stands in for Cache Storage and the worker; jsdom has neither. */
const version = import.meta.env.VITE_DATA_VERSION as string;
const COMPLETE = [`data/showcase/index.json?v=${version}`, "index.html"];
function browserWith(copies: Record<string, string[]>, controlled: boolean) {
  vi.stubGlobal("caches", {
    keys: () => Promise.resolve(Object.keys(copies)),
    open: (name: string) =>
      Promise.resolve({
        match: (url: string) =>
          Promise.resolve(copies[name]?.some((f) => url === `${window.location.origin}/${f}`)),
      }),
  });
  Object.defineProperty(navigator, "serviceWorker", {
    configurable: true,
    value: { controller: controlled ? {} : null },
  });
}

beforeEach(() => {
  online = true;
  vi.spyOn(navigator, "onLine", "get").mockImplementation(() => online);
});
afterEach(() => {
  window.history.replaceState(null, "", "/");
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "serviceWorker");
});

function open(path: string, search: SearchApi = offlineSearch) {
  window.history.replaceState(null, "", path);
  renderApp(memorySource(committedFiles()), offlineRoutes, search);
}

describe("the offline notice (FR-006)", () => {
  it("appears and disappears with the connection, in a live region that stays", async () => {
    browserWith({ "travel-check-copy-abc": COMPLETE }, true);
    open("/");
    await screen.findByRole("contentinfo");
    const region = within(screen.getByRole("banner")).getByRole("status");
    expect(region).toBeEmptyDOMElement();
    setOnline(false);
    await waitFor(() => {
      expect(region).toHaveTextContent(
        "You are offline. The example routes work from the copy saved on this device. Search across all routes and the map’s background need a connection.",
      );
    });
    setOnline(true);
    expect(region).toBeEmptyDOMElement();
  });

  it.each([
    ["no copy exists", { "travel-check-share": COMPLETE }, true],
    ["the page has no worker", { "travel-check-copy-abc": COMPLETE }, false],
    ["the copy is still being saved", { "travel-check-copy-abc": COMPLETE.slice(0, 1) }, true],
    [
      "the copy is of another data version",
      { "travel-check-copy-abc": ["data/showcase/index.json?v=other", "index.html"] },
      true,
    ],
  ] as [string, Record<string, string[]>, boolean][])(
    "does not claim a saved copy when %s",
    async (_name, names, controlled) => {
      browserWith(names, controlled);
      open("/");
      await screen.findByRole("contentinfo");
      setOnline(false);
      await act(() => new Promise((resolve) => setTimeout(resolve, 10)));
      expect(within(screen.getByRole("banner")).getByRole("status")).toHaveTextContent(
        /^You are offline\. Search and other routes need a connection\.$/,
      );
    },
  );
});

describe("offline answers (FR-007)", () => {
  it("offers the example airports, with a retry that uses the returned connection", async () => {
    const user = userEvent.setup();
    const airports = vi
      .fn<SearchApi["airports"]>()
      .mockResolvedValueOnce(OFFLINE)
      .mockResolvedValue({ ok: true, value: apiFixture("airports.json") as never });
    open("/", { ...offlineSearch, airports });
    const find = await screen.findByRole("region", { name: "Find a trip" });
    await user.click(within(find).getByRole("combobox", { name: "From" }));
    const text = "Searching all routes needs a connection, so only the example routes are offered.";
    expect(await within(find).findByText(text)).toBeVisible();
    await user.click(within(find).getByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(within(find).queryByText(text)).not.toBeInTheDocument();
    });
  });

  it("says that a pair outside the examples needs a connection", async () => {
    const user = userEvent.setup();
    open("/", {
      ...offlineSearch,
      airports: () => Promise.resolve({ ok: true, value: apiFixture("airports.json") as never }),
    });
    const find = await screen.findByRole("region", { name: "Find a trip" });
    for (const [label, code] of [
      ["From", "LIT"],
      ["To", "BOS"],
    ] as const) {
      await user.type(within(find).getByRole("combobox", { name: label }), code);
      await user.click(await within(find).findByRole("option", { name: new RegExp(code) }));
    }
    expect(await within(find).findByText("These itineraries need a connection.")).toBeVisible();
    expect(within(find).getByRole("button", { name: "Retry" })).toBeVisible();
  });

  it("searches the examples for flight numbers, with a retry", async () => {
    open("/check?flights=DL3080,DL524");
    const find = await screen.findByRole("region", { name: "Find a trip" });
    expect(
      await within(find).findByText(/Searching all routes needs a connection\. Searching the/),
    ).toBeVisible();
    expect(within(find).getByRole("button", { name: /LIT to LGA/ })).toBeVisible();
    expect(within(find).getByRole("button", { name: "Retry" })).toBeVisible();
  });

  it.each([
    ["DL1634,DL467", /DL 1634 then DL 467 could not be checked: not every example/, 0],
    ["DL3080,DL524", /Not every example route could be loaded, so there may be more/, 1],
  ])("never says the examples lack %s when some did not load", async (flights, text, found) => {
    const source = memorySource(committedFiles());
    window.history.replaceState(null, "", `/check?flights=${flights}`);
    renderApp(
      {
        ...source,
        getRoute: (id) => (id === "COS-LGA" ? Promise.resolve(OFFLINE) : source.getRoute(id)),
      },
      offlineRoutes,
      offlineSearch,
    );
    const find = await screen.findByRole("region", { name: "Find a trip" });
    expect(await within(find).findByText(text)).toBeVisible();
    expect(within(find).queryByText(/is not on one of the example routes/)).toBeNull();
    expect(within(find).queryByText(/always available/)).toBeNull();
    expect(within(find).queryAllByRole("button", { name: /LIT to LGA/ })).toHaveLength(found);
    expect(within(find).getByRole("button", { name: "Retry" })).toBeVisible();
  });

  it("says that an example's saved list may not be complete", async () => {
    open("/?route=LIT-LGA");
    expect(
      await screen.findByText(/12 one-stop itineraries.*These are the saved ones; with a/),
    ).toBeVisible();
  });

  it("says that a route outside the examples needs a connection", async () => {
    open("/?route=LIT-BOS");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("This route needs a connection");
    expect(alert).not.toHaveTextContent(/%/);
    expect(within(alert).getByRole("button", { name: "Retry" })).toBeVisible();
  });
});

describe("shared text (US2)", () => {
  const kept = new Map<string, string>();
  beforeEach(() => {
    kept.clear();
    vi.stubGlobal("caches", {
      has: (n: string) => Promise.resolve(kept.has(n)),
      keys: () => Promise.resolve([...kept.keys()]),
      delete: (n: string) => Promise.resolve(kept.delete(n)),
      open: (n: string) =>
        Promise.resolve({ match: () => Promise.resolve(new Response(kept.get(n))) }),
    });
  });

  it("is in the box and looked up, and the address is the lookup's link", async () => {
    kept.set("travel-check-share", "Ann Example\nDL1565, DL557");
    const asked: string[] = [];
    open("/?share=1", {
      ...offlineSearch,
      lookup: (flights, date) => {
        asked.push(`${flights.join()}@${date ?? ""}`);
        return Promise.resolve({
          ok: true,
          value: apiFixture("lookup/DL1565,DL557.json") as Lookup,
        });
      },
    });
    const find = await screen.findByRole("region", { name: "Find a trip" });
    expect(within(find).getByLabelText(/Flight numbers, or text/)).toHaveValue(
      "Ann Example\nDL1565, DL557",
    );
    expect(await within(find).findByText("Read: DL 1565, DL 557")).toBeVisible();
    expect(asked).toEqual(["DL1565,DL557@"]);
    expect(window.location.pathname + window.location.search).toBe("/check/?flights=DL1565,DL557");
    expect(kept.size).toBe(0);
  });

  it("is deleted by any later page load, and then not used", async () => {
    kept.set("travel-check-share", "DL1565");
    expect(takeSharedText("/")).toBeNull();
    await waitFor(() => {
      expect(kept.size).toBe(0);
    });
    window.history.replaceState(null, "", "/?share=1");
    expect(await takeSharedText("/")).toBeNull();
    expect(window.location.search).toBe("");
  });

  it("opens as usual when the browser blocks storage", async () => {
    vi.stubGlobal("caches", { has: () => Promise.reject(new DOMException("blocked")) });
    window.history.replaceState(null, "", "/?share=1");
    expect(await takeSharedText("/")).toBeNull();
  });
});

describe("the install button (FR-013)", () => {
  it("is in the footer only while the browser offers installation", async () => {
    const user = userEvent.setup();
    listenForInstall();
    open("/");
    const footer = await screen.findByRole("contentinfo");
    const button = () => within(footer).queryByRole("button", { name: "Install the app" });
    expect(button()).toBeNull();
    const prompt = vi.fn(() => Promise.resolve());
    const offer = () => {
      const event = new Event("beforeinstallprompt", { cancelable: true });
      act(() => {
        window.dispatchEvent(Object.assign(event, { prompt }));
      });
      return event;
    };
    expect(offer().defaultPrevented).toBe(false); // the browser's own control stays
    const shown = button();
    if (!shown) throw new Error("no button");
    await user.click(shown);
    expect(prompt).toHaveBeenCalledTimes(1);
    expect(button()).toBeNull(); // an offer works once
    offer();
    expect(button()).not.toBeNull();
    act(() => {
      window.dispatchEvent(new Event("appinstalled"));
    });
    expect(button()).toBeNull();
  });
});
