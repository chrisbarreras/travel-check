import { render } from "@testing-library/react";
import { App } from "../../src/App";
import { takeSharedText } from "../../src/app/share";
import { ErrorBoundary } from "../../src/components/ErrorBoundary";
import { DataSourceProvider, memorySource, routedSource, type DataSource } from "../../src/data";
import type { ApiRouteLoader, SearchApi } from "../../src/data/api";
import { committedFiles } from "./committed";

/** The app over the committed files, combined as in production: showcase routes from the
 * files, others from `api` when given (specs/006), else "not covered". */
export function renderApp(
  source: DataSource = memorySource(committedFiles()),
  api?: ApiRouteLoader,
  search?: SearchApi,
) {
  return render(
    <ErrorBoundary>
      <DataSourceProvider source={routedSource(source, undefined, api, search)}>
        <App shared={takeSharedText("/")} />
      </DataSourceProvider>
    </ErrorBoundary>,
  );
}
