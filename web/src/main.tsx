import "@fontsource-variable/inter/wght.css";
import "@fontsource-variable/space-grotesk/wght.css";
import "./styles/tokens.css";
import "./styles/global.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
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

const root = document.getElementById("root");
if (root) {
  createRoot(root).render(
    <StrictMode>
      <ErrorBoundary>
        <DataSourceProvider
          source={routedSource(staticSource(import.meta.env.BASE_URL), apiBase())}
        >
          <App />
        </DataSourceProvider>
      </ErrorBoundary>
    </StrictMode>,
  );
}
