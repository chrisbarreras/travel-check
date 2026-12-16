import { useOnline, useSavedCopy } from "../app/online";

/** Says when the device is offline and what still works (specs/009 FR-006). The live region
 * stays on the page, so screen readers announce the change. */
export function OfflineNotice() {
  const online = useOnline();
  const saved = useSavedCopy(online);
  return (
    <div role="status" aria-live="polite">
      {online ? null : (
        <p className="notice offline-notice">
          {saved
            ? "You are offline. The example routes work from the copy saved on this device. Search across all routes and the map’s background need a connection."
            : "You are offline. Search and other routes need a connection."}
        </p>
      )}
    </div>
  );
}
