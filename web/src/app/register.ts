// Registers the service worker after the page has loaded, so saving the offline copy never
// competes with the first view (specs/009 FR-005).
export function registerWorker(baseUrl: string): void {
  if (!("serviceWorker" in navigator)) return;
  const register = () => {
    navigator.serviceWorker.register(`${baseUrl}sw.js`).catch((error: unknown) => {
      // The site works without it, as before.
      console.warn("Travel Check: the offline copy is not available", error);
    });
  };
  if (document.readyState === "complete") register();
  else window.addEventListener("load", register, { once: true });
}
