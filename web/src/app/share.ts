// Text shared from another app (specs/009 US2): the service worker kept it on this device and
// opened the page at ?share=1 (contracts/worker.md, rule 1).
import { useEffect, useState } from "react";
import { SHARE_CACHE, SHARE_KEY } from "../sw/worker";

/** Reads the kept text and deletes it. */
async function readKept(baseUrl: string): Promise<string | null> {
  if (!("caches" in window)) return null;
  try {
    if (!(await caches.has(SHARE_CACHE))) return null;
    const cache = await caches.open(SHARE_CACHE);
    const kept = await cache.match(new URL(`${baseUrl}${SHARE_KEY}`, window.location.href).href);
    const text = kept ? await kept.text() : "";
    await caches.delete(SHARE_CACHE);
    return text === "" ? null : text;
  } catch {
    return null; // storage is blocked: open as usual
  }
}

/**
 * Call once per page load, before rendering. On a page opened by a share: clears the address
 * and gives the text. On any other page: null, and text left from an unfinished share is
 * deleted, so nothing shared stays on the device after the next visit (FR-010).
 */
export function takeSharedText(baseUrl: string): Promise<string | null> | null {
  const asked = new URLSearchParams(window.location.search).has("share");
  if (asked) window.history.replaceState(null, "", baseUrl);
  const read = readKept(baseUrl);
  return asked ? read : null;
}

export type Shared = { state: "reading" } | { state: "done"; text: string | null };

export function useSharedText(taken: Promise<string | null> | null): Shared {
  const [shared, setShared] = useState<Shared>(
    taken ? { state: "reading" } : { state: "done", text: null },
  );
  useEffect(() => {
    let current = true;
    void taken?.then((text) => {
      if (current) setShared({ state: "done", text });
    });
    return () => {
      current = false;
    };
  }, [taken]);
  return shared;
}
