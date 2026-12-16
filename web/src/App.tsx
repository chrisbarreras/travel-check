import { useState } from "react";
import { Footer } from "./components/Footer";
import { LoadError } from "./components/LoadError";
import { Skeleton } from "./components/Skeleton";
import { useShowcase } from "./data";
import { Explorer } from "./explorer/Explorer";
import { MethodView } from "./method/MethodView";
import { parseCheckLink } from "./search/parse";

/** A /check address (specs/007-route-search FR-011): /check?flights=DL988,DL1497&date=… */
function checkQuery() {
  // A /check address without flights (for example after moving on) is not a lookup.
  const lookup =
    /\/check\/?$/.test(window.location.pathname) &&
    new URLSearchParams(window.location.search).has("flights");
  return lookup ? parseCheckLink(window.location.search) : null;
}

export function App() {
  const showcase = useShowcase();
  const methodView = new URLSearchParams(window.location.search).get("view") === "method";
  const [check] = useState(checkQuery);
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
      </header>
      <main id="main" aria-busy={showcase.state === "loading"}>
        {showcase.state === "loading" ? <Skeleton /> : null}
        {showcase.state === "ready" && methodView ? (
          <MethodView index={showcase.view.index} />
        ) : null}
        {showcase.state === "ready" && !methodView ? (
          <Explorer index={showcase.view.index} check={check} />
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
