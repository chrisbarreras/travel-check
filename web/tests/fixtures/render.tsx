import { render } from "@testing-library/react";
import { App } from "../../src/App";
import { ErrorBoundary } from "../../src/components/ErrorBoundary";
import { DataSourceProvider, memorySource, routedSource, type DataSource } from "../../src/data";
import type { ApiRouteLoader } from "../../src/data/api";
import { committedFiles } from "./committed";

/** The app over the committed files, combined as in production: showcase routes from the
 * files, others from `api` when given (specs/006), else "not covered". */
export function renderApp(
  source: DataSource = memorySource(committedFiles()),
  api?: ApiRouteLoader,
) {
  return render(
    <ErrorBoundary>
      <DataSourceProvider source={routedSource(source, undefined, api)}>
        <App />
      </DataSourceProvider>
    </ErrorBoundary>,
  );
}
