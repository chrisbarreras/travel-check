// Whether the device is offline, and whether the offline copy is there (specs/009 research R5).
import { useEffect, useState, useSyncExternalStore } from "react";
import { COPY_PREFIX } from "../sw/worker";

function subscribe(changed: () => void): () => void {
  window.addEventListener("online", changed);
  window.addEventListener("offline", changed);
  return () => {
    window.removeEventListener("online", changed);
    window.removeEventListener("offline", changed);
  };
}

/** False only when the browser reports no network at all; "online" proves nothing. */
export function useOnline(): boolean {
  return useSyncExternalStore(subscribe, () => navigator.onLine);
}

/** True when this page has the worker and a complete copy exists: copies are never partial. */
export async function hasSavedCopy(): Promise<boolean> {
  if (!("serviceWorker" in navigator) || !navigator.serviceWorker.controller) return false;
  try {
    return (await caches.keys()).some((name) => name.startsWith(COPY_PREFIX));
  } catch {
    return false; // storage is blocked
  }
}

/** Whether a copy is saved, asked each time the device goes offline. */
export function useSavedCopy(online: boolean): boolean {
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    if (online) return;
    let current = true;
    void hasSavedCopy().then((yes) => {
      if (current) setSaved(yes);
    });
    return () => {
      current = false;
    };
  }, [online]);
  return saved;
}
