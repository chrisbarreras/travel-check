import "@fontsource-variable/inter/wght.css";
import "@fontsource-variable/space-grotesk/wght.css";
import "./styles/tokens.css";
import "./styles/global.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { listenForInstall } from "./app/install";
import { registerWorker } from "./app/register";
import { takeSharedText } from "./app/share";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { DataSourceProvider, routedSource, staticSource } from "./data";

declare global {
  interface Window {
    /** Browser tests point the page at a stand-in API (tests/browser.ts). */
    __travelCheckApiBase?: string;
  }
}

/** The data service's address (specs/006 research R9): set at build time with VITE_API_BASE. */
function apiBase(): string | undefined {
  return window.__travelCheckApiBase ?? (import.meta.env.VITE_API_BASE as string | undefined);
}

const files = staticSource(
  import.meta.env.BASE_URL,
  undefined,
  import.meta.env.VITE_DATA_VERSION as string,
);
listenForInstall();
if (import.meta.env.PROD && import.meta.env.VITE_OFFLINE_COPY === "on") {
  registerWorker(import.meta.env.BASE_URL);
}

const shared = takeSharedText(import.meta.env.BASE_URL);

const root = document.getElementById("root");
if (root) {
  createRoot(root).render(
    <StrictMode>
      <ErrorBoundary>
        <DataSourceProvider source={routedSource(files, apiBase())}>
          <App shared={shared} />
        </DataSourceProvider>
      </ErrorBoundary>
    </StrictMode>,
  );
}
