// One source for the explorer (specs/006-risk-api contracts/data-access.md): the index,
// landing, manifest and the showcase routes always come from the static files, at once;
// any other route comes from the API, when one is configured.
import type { DataVersion } from "@contract";
import { apiRouteLoader, apiSearch, type ApiRouteLoader, type SearchApi } from "./api";
import { isRouteId } from "./route";
import type { DataSource, Result } from "./types";

/** The data version of the static files, from their manifest (research R4). */
export async function staticVersion(source: DataSource): Promise<Result<DataVersion>> {
  const manifest = await source.getManifest();
  if (!manifest.ok) return manifest;
  const m = manifest.value;
  return {
    ok: true,
    value: {
      code_version: m.code_version,
      git_commit: m.git_commit,
      config_sha256: m.config_sha256,
      notes_sha256: m.notes_sha256,
    },
  };
}

/**
 * `apiBase` is the API's address (`VITE_API_BASE`), or empty when no API is configured: then
 * a route outside the showcase says only the example routes are available (`no_service`).
 */
export function routedSource(
  staticSource: DataSource,
  apiBase: string | undefined,
  loader?: ApiRouteLoader,
  search?: SearchApi,
): DataSource {
  const fromApi =
    loader ?? (apiBase ? apiRouteLoader(apiBase, () => staticVersion(staticSource)) : undefined);
  return {
    search: search ?? (apiBase ? apiSearch(apiBase, () => staticVersion(staticSource)) : null),
    getIndex: () => staticSource.getIndex(),
    getLanding: () => staticSource.getLanding(),
    getManifest: () => staticSource.getManifest(),
    async getFullRoute(routeId) {
      return fromApi ? fromApi(routeId) : null;
    },
    async getRoute(routeId, onWaking) {
      const index = await staticSource.getIndex();
      if (!index.ok) return index;
      if (index.value.routes.some((r) => r.route_id === routeId)) {
        return staticSource.getRoute(routeId);
      }
      if (!isRouteId(routeId)) {
        return {
          ok: false,
          error: { kind: "not_covered", file: routeId, detail: "not a route id" },
        };
      }
      if (!fromApi) {
        // Without a data service the site cannot tell whether the route is covered: say only
        // what is true (review round 4).
        return {
          ok: false,
          error: { kind: "no_service", file: routeId, detail: "no data service is configured" },
        };
      }
      return fromApi(routeId, onWaking);
    },
  };
}
