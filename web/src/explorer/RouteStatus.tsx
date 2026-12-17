import type { RouteState } from "../data";

/**
 * What a route shows when it has no data to show yet (specs/006 FR-017, FR-018): waking,
 * unavailable, not covered, or covered only in the other direction. Never a number.
 */
/**
 * The waking message's live region. It stays on the page and only its text changes, so
 * screen readers announce the message reliably (review round 7).
 */
export function WakingStatus({ waking }: { waking: boolean }) {
  return (
    <div role="status" aria-live="polite">
      {waking ? (
        <section className="route-status">
          <p>Waking the data service, this can take up to a minute.</p>
        </section>
      ) : null}
    </div>
  );
}

export function RouteStatus({
  state,
  onBack,
  onOpen,
}: {
  state: RouteState;
  /** Opens the default example. */
  onBack: () => void;
  /** Opens another route (the covered direction). */
  onOpen: (routeId: string) => void;
}) {
  const back = (
    <button type="button" className="link-button" onClick={onBack}>
      Back to the example
    </button>
  );
  switch (state.state) {
    case "waking":
      return null; // in the live region below, which is always on the page
    case "unavailable":
      return (
        <section className="route-status" role="alert">
          <h3>This route is unavailable right now</h3>
          <p>
            The data service could not provide this route right now. Nothing is shown without its
            data.
          </p>
          <p className="route-status-actions">
            <button type="button" onClick={state.retry}>
              Retry
            </button>{" "}
            {back}
          </p>
        </section>
      );
    case "offline":
      return (
        <section className="route-status" role="alert">
          <h3>This route needs a connection</h3>
          <p>You were offline when it was requested. Nothing is shown without its data.</p>
          <p className="route-status-actions">
            <button type="button" onClick={state.retry}>
              Retry
            </button>{" "}
            {back}
          </p>
        </section>
      );
    case "examples_only":
      return (
        <section className="route-status" role="alert">
          <h3>Only the example routes are available here</h3>
          <p>This site shows the example routes listed in the route picker right now.</p>
          <p className="route-status-actions">{back}</p>
        </section>
      );
    case "not_covered":
      return (
        <section className="route-status" role="alert">
          <h3>No one-stop itinerary on this route is covered</h3>
          <p>
            {state.message ?? "No one-stop itinerary on this route is covered in the data period."}
          </p>
          <p className="route-status-actions">{back}</p>
        </section>
      );
    case "reverse_covered":
      return (
        <section className="route-status" role="alert">
          <h3>Only the other direction has covered one-stop itineraries</h3>
          <p className="route-status-actions">
            <button
              type="button"
              className="link-button"
              onClick={() => {
                onOpen(state.reverseRouteId);
              }}
            >
              Open {state.reverseRouteId.replace("-", " to ")}
            </button>{" "}
            {back}
          </p>
        </section>
      );
    default:
      return null;
  }
}
