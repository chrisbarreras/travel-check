// "Find a trip": browse by airports or look up flight numbers (specs/007-route-search
// contracts/search-ui.md). Tabs follow the ARIA tabs pattern: arrow keys move between them.
import type { ShowcaseIndex } from "@contract";
import { useId, useRef, useState } from "react";
import { periodText } from "../format";
import { Browse } from "./BrowsePanel";
import { LookupPanel } from "./LookupPanel";
import type { TripQuery } from "./parse";

type Tab = "airports" | "flights";

export function FindTrip({
  index,
  initial,
  text = null,
  onOpen,
}: {
  index: ShowcaseIndex;
  /** A lookup from a /check link. */
  initial: TripQuery | null;
  /** Text shared from another app, which `initial` was read from (specs/009 US2). */
  text?: string | null;
  onOpen: (routeId: string, itineraryId: string) => void;
}) {
  const id = useId();
  const [tab, setTab] = useState<Tab>(initial ? "flights" : "airports");
  const refs = {
    airports: useRef<HTMLButtonElement>(null),
    flights: useRef<HTMLButtonElement>(null),
  };
  const tabs: { key: Tab; label: string }[] = [
    { key: "airports", label: "By airports" },
    { key: "flights", label: "By flight numbers" },
  ];
  const tabId = (k: Tab) => `${id}-tab-${k}`;
  const panelId = (k: Tab) => `${id}-panel-${k}`;
  return (
    <section className="find-trip" aria-labelledby={`${id}-heading`}>
      <h2 id={`${id}-heading`}>Find a trip</h2>
      <p className="muted">
        Covered trips with one or two stops in U.S. on-time data, {periodText(index.period)}.
      </p>
      <div role="tablist" aria-label="Find a trip by" className="tabs">
        {tabs.map((t) => (
          <button
            key={t.key}
            ref={refs[t.key]}
            id={tabId(t.key)}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            aria-controls={panelId(t.key)}
            tabIndex={tab === t.key ? 0 : -1}
            onClick={() => {
              setTab(t.key);
            }}
            onKeyDown={(e) => {
              if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
                e.preventDefault();
                const next: Tab = tab === "airports" ? "flights" : "airports";
                setTab(next);
                refs[next].current?.focus();
              }
            }}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div
        id={panelId("airports")}
        role="tabpanel"
        aria-labelledby={tabId("airports")}
        hidden={tab !== "airports"}
      >
        <Browse index={index} onOpen={onOpen} />
      </div>
      <div
        id={panelId("flights")}
        role="tabpanel"
        aria-labelledby={tabId("flights")}
        hidden={tab !== "flights"}
      >
        <LookupPanel index={index} initial={initial} pasted={text} onOpen={onOpen} />
      </div>
    </section>
  );
}
