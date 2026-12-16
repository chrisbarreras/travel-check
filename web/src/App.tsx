import { useState } from "react";
import { useSharedText } from "./app/share";
import { Footer } from "./components/Footer";
import { LoadError } from "./components/LoadError";
import { OfflineNotice } from "./components/OfflineNotice";
import { Skeleton } from "./components/Skeleton";
import { useShowcase } from "./data";
import { Explorer } from "./explorer/Explorer";
import { MethodView } from "./method/MethodView";
import { parseCheckLink, parseTrip, type TripQuery } from "./search/parse";

/** A /check address (specs/007-route-search FR-011): /check?flights=DL988,DL1497&date=… */
function checkQuery(): TripQuery | null {
  // A /check address without flights (for example after moving on) is not a lookup.
  const lookup =
    /\/check\/?$/.test(window.location.pathname) &&
    new URLSearchParams(window.location.search).has("flights");
  return lookup ? parseCheckLink(window.location.search) : null;
}

export function App({
  shared: taken = null,
}: {
  /** Text shared from another app, from takeSharedText (specs/009 US2). */
  shared?: Promise<string | null> | null;
}) {
  const showcase = useShowcase();
  const methodView = new URLSearchParams(window.location.search).get("view") === "method";
  const [check] = useState(checkQuery);
  const shared = useSharedText(taken);
  const loading = showcase.state === "loading" || shared.state === "reading";
  return (
    <>
      <header className="header">
        <h1>Travel Check</h1>
        <p className="lead">How often did a flight connection actually work?</p>
        <p className="header-links">
          <a href={`${import.meta.env.BASE_URL}?view=method`}>How the numbers work</a>
        </p>
        <p className="notice">
          A year of U.S. on-time data. Find a trip by airports or flight numbers, or start with an
          example route below.
        </p>
        <OfflineNotice />
      </header>
      <main id="main" aria-busy={loading}>
        {loading ? <Skeleton /> : null}
        {showcase.state === "ready" && methodView ? (
          <MethodView index={showcase.view.index} />
        ) : null}
        {showcase.state === "ready" && !methodView && shared.state === "done" ? (
          <Explorer
            index={showcase.view.index}
            check={shared.text === null ? check : parseTrip(shared.text)}
            text={shared.text}
          />
        ) : null}
        {showcase.state === "error" ? <LoadError /> : null}
      </main>
      {showcase.state === "ready" ? (
        <Footer index={showcase.view.index} builtAt={showcase.view.builtAt} />
      ) : (
        <Footer />
      )}
    </>
  );
}
