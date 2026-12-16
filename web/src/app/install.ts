// The browser's offer to install the site (specs/009 US3, research R6). Only Chromium browsers
// send it; elsewhere there is never an offer, and so no button.
import { useSyncExternalStore } from "react";

interface InstallOffer extends Event {
  prompt(): Promise<unknown>;
}

let offer: InstallOffer | null = null;
const listeners = new Set<() => void>();

function set(next: InstallOffer | null): void {
  offer = next;
  for (const changed of listeners) changed();
}

/** Call before the page renders: the browser may make its offer at any time after load. */
export function listenForInstall(): void {
  // Not stopped with preventDefault, so the browser's own install control stays.
  window.addEventListener("beforeinstallprompt", (event) => {
    set(event as InstallOffer);
  });
  window.addEventListener("appinstalled", () => {
    set(null);
  });
}

function subscribe(changed: () => void): () => void {
  listeners.add(changed);
  return () => listeners.delete(changed);
}

/** Opens the browser's install question, or null while there is no offer. */
export function useInstall(): (() => void) | null {
  const current = useSyncExternalStore(subscribe, () => offer);
  if (!current) return null;
  return () => {
    set(null); // an offer can be used once; the browser makes a new one
    current.prompt().catch((error: unknown) => {
      console.warn("Travel Check: the browser did not open its install question", error);
    });
  };
}
