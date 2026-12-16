// Browser-only types of the data-access module (data-model.md, Web-side types).
import type { SearchApi } from "./api";
import type {
  AirportInfo,
  RouteFile,
  ShowcaseComparison,
  ShowcaseIndex,
  ShowcaseItinerary,
  ShowcaseManifest,
} from "@contract";

export interface DataError {
  /**
   * Static files: network, not_found or invalid. API routes (specs/006 contracts/data-access.md)
   * add not_covered, reverse_covered, unavailable and version_mismatch, and offline when the
   * device has no connection (specs/009).
   */
  kind:
    | "network"
    | "not_found"
    | "invalid"
    | "not_covered"
    | "reverse_covered"
    | "unavailable"
    | "offline"
    | "version_mismatch"
    | "no_service";
  /** The file's path below data/showcase/, for example "landing.json", or an API path. */
  file: string;
  /** For the console and tests only; visitors see a plain message. */
  detail: string;
  /** For reverse_covered: the covered direction, for example "LIT-LGA". */
  reverseRouteId?: string;
  /** For not_covered: the service's plain message, which names the data period. */
  message?: string;
}

/** A route and the airports it names beyond the index's (API routes carry their own). */
export interface RouteData {
  route: RouteFile;
  airports: AirportInfo[];
}

/** Called while a sleeping data service is waking (specs/006 FR-017). */
export type OnWaking = () => void;

export type Result<T> = { ok: true; value: T } | { ok: false; error: DataError };

/** The provider interface: the one place showcase data comes from (FR-011, FR-013). */
export interface DataSource {
  getIndex(): Promise<Result<ShowcaseIndex>>;
  getLanding(): Promise<Result<RouteFile>>;
  getRoute(routeId: string, onWaking?: OnWaking): Promise<Result<RouteData>>;
  /**
   * For a showcase route, its complete itinerary list from the data service (a showcase file
   * holds at most 12; specs/006 FR-004), or null when there is no service. Never waits on a
   * sleeping service's message: the static file is already shown.
   */
  getFullRoute?(routeId: string): Promise<Result<RouteData> | null>;
  getManifest(): Promise<Result<ShowcaseManifest>>;
  /**
   * The search endpoints (specs/007-route-search), or null when there is no data service:
   * then search covers the example routes only.
   */
  search?: SearchApi | null;
}

/** What the landing screen renders: validated and cross-checked. */
export interface LandingView {
  index: ShowcaseIndex;
  landing: RouteFile;
  manifest: ShowcaseManifest;
  comparison: ShowcaseComparison;
  /** The itinerary with the higher rate (`itinerary_a`). */
  a: ShowcaseItinerary;
  b: ShowcaseItinerary;
  /** `manifest.run.run_at`: the contract types `run` loosely, so it is checked here. */
  builtAt: string;
}

/** A route for the explorer: validated, cross-checked, itineraries in departure order. */
export interface RouteView {
  route: RouteFile;
  origin: AirportInfo;
  dest: AirportInfo;
  itineraries: ShowcaseItinerary[];
  /** The index's airports and the route's own, for the map and labels. */
  airports: AirportInfo[];
}
