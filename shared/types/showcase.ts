/* Generated from shared/schemas/showcase.schema.json by json-schema-to-typescript@15.0.4 (`flight-pipeline schemas`). Do not edit. */

/**
 * Published showcase files (specs/002-showcase-data-pipeline contracts/outputs.md) and API responses (specs/006-risk-api contracts/api.md). Generated from flight_pipeline.showcase.models; do not edit.
 */
export interface Showcase {
  [k: string]: unknown;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "AirlineCoverage".
 */
export interface AirlineCoverage {
  airline: string;
  itineraries: number;
  note: string;
  sold_passengers: number;
}
/**
 * An airport on the showcase map (specs/004-explorer-core FR-001), from airportsdata.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "AirportInfo".
 */
export interface AirportInfo {
  city: string;
  code: string;
  lat: number;
  lon: number;
  name: string;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "AirportList".
 */
export interface AirportList {
  airports: CoveredAirport[];
  data_version: DataVersion;
  period: DataPeriod;
}
/**
 * An airport that starts or ends a covered route, with its covered arrivals.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "CoveredAirport".
 */
export interface CoveredAirport {
  city: string;
  code: string;
  destinations: string[];
  name: string;
}
/**
 * The identities that change the data, as in the Phase 1 manifest (research R4): the
 * package version, the commit the data was built from (so a fix without a version bump
 * still gives a new version; review round 1), and the configuration and notes checksums.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "DataVersion".
 */
export interface DataVersion {
  code_version: string;
  config_sha256: string;
  git_commit: string;
  notes_sha256: string;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "DataPeriod".
 */
export interface DataPeriod {
  db1b_quarters: string[];
  end: string;
  start: string;
}
/**
 * A faster comparable itinerary whose feasibility is shown, by the paired interval, to
 * be no more than the margin worse (research R8). Both rates carry their samples
 * (Principle I): the alternative may not be in the same file.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "Alternative".
 */
export interface Alternative {
  ci_high: number;
  ci_low: number;
  itinerary_id: string;
  minutes_saved: number;
  rate_other: Rate;
  rate_this: Rate;
  shared_days: number;
}
/**
 * Connection feasibility with its sample. The data period is the file's ``period``.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "Rate".
 */
export interface Rate {
  count_feasible: number;
  definition: "connection_feasibility";
  paired_days: number;
  rate: number | null;
  status: "ok" | "insufficient_data";
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "ApiError".
 */
export interface ApiError {
  error: "not_covered" | "reverse_covered" | "bad_request" | "not_found" | "too_many_requests" | "starting";
  message: string;
  retry_after_s: number | null;
  reverse_route_id: string | null;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "ApiItinerary".
 */
export interface ApiItinerary {
  data_version: DataVersion;
  itinerary: ShowcaseItinerary;
  period: DataPeriod;
  route_id: string;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "ShowcaseItinerary".
 */
export interface ShowcaseItinerary {
  airline: string;
  airline_out: string;
  buffer: Buffer;
  connecting_options: ConnectingOption[];
  daily: DailySeries;
  excluded_days: ExcludedDays;
  failures: FailureBreakdown;
  faster_alternatives: Alternative[];
  find: FindParams;
  hub: string;
  itinerary_id: string;
  min_connection_min: number;
  monthly: MonthRate[];
  partner_connection: boolean;
  result: Rate;
  schedule: Schedule;
  schedule_warnings: ScheduleWarnings;
  sold: SoldRouting;
  tight_layover: boolean;
}
/**
 * The recommended layover against the scheduled one. ``actual_layover_min`` is the
 * median scheduled layover; ``scheduled_at_least_share`` is the share of operated days
 * whose scheduled layover was at least the recommendation, since a median hides a layover
 * that varies by day (review round 2).
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "Buffer".
 */
export interface Buffer {
  actual_layover_min: number;
  needed_layover_min: number | null;
  operated_days: number;
  scheduled_at_least_share: number | null;
  share: number;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "ConnectingOption".
 */
export interface ConnectingOption {
  better: boolean;
  ci_high: number | null;
  ci_low: number | null;
  itinerary_id: string;
  outbound_dep_local_min: number;
  rate: Rate;
}
/**
 * One entry per paired day: offset from the period start, actual slack in whole minutes
 * (null for cancelled or diverted days) and an outcome code (F feasible, T too little time,
 * C cancelled, D diverted), compact for the transfer-time slider (ADR-0006).
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "DailySeries".
 */
export interface DailySeries {
  day_offset: number[];
  outcome: string;
  slack_min: (number | null)[];
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "ExcludedDays".
 */
export interface ExcludedDays {
  end_of_period: number;
  not_connecting: number;
  quality: number;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "FailureBreakdown".
 */
export interface FailureBreakdown {
  cancelled: number;
  diverted: number;
  dominant: "too_little_time" | "cancelled" | "diverted" | "none";
  too_little_time: number;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "FindParams".
 */
export interface FindParams {
  airlines: string[];
  dest: string;
  legs: FindLeg[];
  origin: string;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "FindLeg".
 */
export interface FindLeg {
  flight_number: string;
  share_of_days: number;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "MonthRate".
 */
export interface MonthRate {
  month: string;
  note_ids: string[];
  paired_days: number;
  rate: number | null;
  status: "ok" | "insufficient_data" | "no_flights";
}
/**
 * Median scheduled times. Local minutes are clock times at each airport. The hub arrival
 * and the inbound flight's duration (specs/004-explorer-core FR-002) are medians over the
 * itinerary's connecting days, the days `layover_min` and `travel_min` use. The hub
 * departure is the hub arrival plus `layover_min`, and the outbound flight's duration is
 * `travel_min` less the inbound flight and the layover, so the parts agree with the totals.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "Schedule".
 */
export interface Schedule {
  arr_local_min: number;
  dep_local_min: number;
  hub_arr_local_min: number;
  hub_dep_local_min: number;
  inbound_min: number;
  layover_min: number;
  nonstop_median_min: number | null;
  nonstop_ratio: number | null;
  outbound_min: number;
  travel_min: number;
}
/**
 * The connection share with its sample: connecting days of the eligible days (days in
 * the period less end-of-period days).
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "ScheduleWarnings".
 */
export interface ScheduleWarnings {
  changes: ScheduleChange[];
  connect_share: number;
  connecting_days: number;
  eligible_days: number;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "ScheduleChange".
 */
export interface ScheduleChange {
  date: string;
  from_local_min: number;
  leg: "inbound" | "outbound";
  to_local_min: number;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "SoldRouting".
 */
export interface SoldRouting {
  passengers: number;
  routing_itineraries: number;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "ApiRoute".
 */
export interface ApiRoute {
  airports: AirportInfo[];
  data_version: DataVersion;
  route: RouteFile;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "RouteFile".
 */
export interface RouteFile {
  comparisons: ShowcaseComparison[];
  disruption_notes: DisruptionNote[];
  itineraries: ShowcaseItinerary[];
  period: DataPeriod;
  route_id: string;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "ShowcaseComparison".
 */
export interface ShowcaseComparison {
  ci_high: number;
  ci_low: number;
  comparison_id: string;
  cross_hub: boolean;
  difference: number;
  itinerary_a: string;
  itinerary_b: string;
  landing: boolean;
  missing_settings_note: string;
  settings_compared: number;
  shared_days: number;
}
/**
 * A known event shown beside measured values; never used in a calculation.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "DisruptionNote".
 */
export interface DisruptionNote {
  airlines: string[];
  airports: string[];
  end: string;
  note_id: string;
  source_url: string;
  start: string;
  text: string;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "Assumptions".
 */
export interface Assumptions {
  boarding_cutoff_min: number;
  buffer_share: number;
  faster_margin: number;
  faster_min_saving_min: number;
  min_connection_default_min: number;
  min_connection_partner_min: number;
  min_sample_days: number;
  monthly_min_sample: number;
  recurrence_threshold: number;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "Attribution".
 */
export interface Attribution {
  licence: string;
  source: string;
  text: string;
  url: string;
}
/**
 * The showcase's balance (FR-008): the caps, the resulting shares of showcase
 * comparisons by airline and hub (a comparison counts for both itineraries' airlines and
 * hubs), the cross-hub share, and any cap curation could not meet. Route shares are in
 * ``routes[].share_of_showcase``.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "Balance".
 */
export interface Balance {
  airline_shares: {
    [k: string]: number;
  };
  caps: BalanceCaps;
  cross_hub_share: number;
  hub_shares: {
    [k: string]: number;
  };
  shortfalls: string[];
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "BalanceCaps".
 */
export interface BalanceCaps {
  airline: number;
  cross_hub_min: number;
  hub: number;
  route: number;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "Coverage".
 */
export interface Coverage {
  airlines: AirlineCoverage[];
  hubs: string[];
  not_covered: NotCovered[];
  period: DataPeriod;
  routes: string[];
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "NotCovered".
 */
export interface NotCovered {
  kind:
    | "international"
    | "two_or_more_stops"
    | "separate_tickets"
    | "non_reporting_airline"
    | "outside_period"
    | "not_in_showcase";
  text: string;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "CoveredRoute".
 */
export interface CoveredRoute {
  dest: string;
  itinerary_count: number;
  origin: string;
  route_id: string;
  showcase: boolean;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "Definition".
 */
export interface Definition {
  key: string;
  methodology_anchor: string;
  text: string;
}
/**
 * One flight number on one leg over the period: its own record, not a connection's.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "FlightRecord".
 */
export interface FlightRecord {
  arr_local_min: number;
  cancelled: number;
  dep_local_min: number;
  dest: string;
  diverted: number;
  excluded: number;
  flight_number: string;
  on_time: number;
  on_time_rate: number | null;
  origin: string;
  scheduled_days: number;
  small_sample: SmallSample | null;
  status: "ok" | "insufficient_data";
}
/**
 * Counts below the minimum sample, with the 95% Wilson interval in whole tenths
 * (constitution I: never a percentage, rank or comparison).
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "SmallSample".
 */
export interface SmallSample {
  count: number;
  high_tenths: number;
  low_tenths: number;
  observed_days: number;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "FlightRecords".
 */
export interface FlightRecords {
  flight: FlightRef;
  /**
   * @maxItems 10
   */
  legs:
    | []
    | [FlightRecord]
    | [FlightRecord, FlightRecord]
    | [FlightRecord, FlightRecord, FlightRecord]
    | [FlightRecord, FlightRecord, FlightRecord, FlightRecord]
    | [FlightRecord, FlightRecord, FlightRecord, FlightRecord, FlightRecord]
    | [FlightRecord, FlightRecord, FlightRecord, FlightRecord, FlightRecord, FlightRecord]
    | [FlightRecord, FlightRecord, FlightRecord, FlightRecord, FlightRecord, FlightRecord, FlightRecord]
    | [FlightRecord, FlightRecord, FlightRecord, FlightRecord, FlightRecord, FlightRecord, FlightRecord, FlightRecord]
    | [
        FlightRecord,
        FlightRecord,
        FlightRecord,
        FlightRecord,
        FlightRecord,
        FlightRecord,
        FlightRecord,
        FlightRecord,
        FlightRecord
      ]
    | [
        FlightRecord,
        FlightRecord,
        FlightRecord,
        FlightRecord,
        FlightRecord,
        FlightRecord,
        FlightRecord,
        FlightRecord,
        FlightRecord,
        FlightRecord
      ];
  total_legs: number;
}
/**
 * One flight number as asked, normalized, and whether the on-time data has it.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "FlightRef".
 */
export interface FlightRef {
  airline: string;
  in_data: boolean;
  number: number;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "Health".
 */
export interface Health {
  built_at: string;
  data_version: DataVersion;
  image_commit: string;
  status: "ok";
}
/**
 * Similar covered connections at a hub, pooled: not specific to any flights (D20).
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "HubPool".
 */
export interface HubPool {
  band: "lt45" | "45_59" | "60_89" | "90_119" | "ge120";
  count_feasible: number;
  hub: string;
  itineraries: number;
  paired_days: number;
  rate: number | null;
  status: "ok" | "too_few";
  time_of_day: "morning" | "afternoon" | "evening";
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "LandingRef".
 */
export interface LandingRef {
  comparison_id: string;
  reason: string;
  route_id: string;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "Lookup".
 */
export interface Lookup {
  /**
   * @maxItems 5
   */
  alternatives:
    | []
    | [LookupMatch]
    | [LookupMatch, LookupMatch]
    | [LookupMatch, LookupMatch, LookupMatch]
    | [LookupMatch, LookupMatch, LookupMatch, LookupMatch]
    | [LookupMatch, LookupMatch, LookupMatch, LookupMatch, LookupMatch];
  alternatives_total: number;
  data_version: DataVersion;
  date: string | null;
  date_in_period: boolean | null;
  /**
   * @minItems 1
   * @maxItems 2
   */
  flights: [FlightRef] | [FlightRef, FlightRef];
  history_month: string | null;
  /**
   * @maxItems 50
   */
  matches: LookupMatch[];
  not_covered: UncoveredPair | null;
  outcome: "found" | "number_not_in_data" | "no_covered_connection" | "not_on_date";
  period: DataPeriod;
  records: FlightRecords[];
  swapped: boolean;
  total_matches: number;
  /**
   * @maxItems 50
   */
  using_either: LookupMatch[];
}
/**
 * One covered itinerary a lookup found; every value is its route document's.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "LookupMatch".
 */
export interface LookupMatch {
  airline: string;
  airline_out: string;
  arr_local_min: number;
  dep_local_min: number;
  dest: string;
  hub: string;
  itinerary_id: string;
  layover_min: number;
  legs: MatchedLeg[];
  month: MonthRate | null;
  numbers_on_date: boolean | null;
  on_date: ("connected" | "not_counted" | "outside_data" | "not_connected") | null;
  origin: string;
  result: Rate;
  route_id: string;
  small_sample: SmallSample | null;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "MatchedLeg".
 */
export interface MatchedLeg {
  flight_number: string;
  role: "inbound" | "outbound";
  share_of_days: number;
}
/**
 * Why two flights in the data form no covered itinerary, with the facts (D22).
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "UncoveredPair".
 */
export interface UncoveredPair {
  first: FlightRecord;
  hub: string | null;
  hub_pool: HubPool | null;
  layover_min: number | null;
  leaves_early_min: number | null;
  max_layover_min: number;
  min_connection_min: number;
  reason:
    | "no_meeting_airport"
    | "returns_to_origin"
    | "no_covered_connections_there"
    | "airlines_not_paired"
    | "leaves_before_arrival"
    | "layover_outside_limits"
    | "not_sold_or_rare";
  second: FlightRecord;
}
/**
 * Pointer to manifest.json. Only identities that change the data are here, so the
 * published bytes do not change with every code commit (the commit is in the manifest).
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "ManifestRef".
 */
export interface ManifestRef {
  code_version: string;
  config_sha256: string;
  manifest: string;
}
/**
 * What is covered for two airports in each direction, and which hubs serve them.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "PairCoverage".
 */
export interface PairCoverage {
  covered: boolean;
  data_version: DataVersion;
  dest: string;
  hubs_from_origin: string[];
  hubs_to_dest: string[];
  origin: string;
  reverse_covered: boolean;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "RouteList".
 */
export interface RouteList {
  data_version: DataVersion;
  period: DataPeriod;
  routes: CoveredRoute[];
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "RouteSummary".
 */
export interface RouteSummary {
  comparison_count: number;
  dest: string;
  file: string;
  itinerary_count: number;
  nonstop_median_min: number | null;
  origin: string;
  regional_origin: boolean;
  route_id: string;
  share_of_showcase: number;
}
/**
 * The fallback parameters, published with the data (decision D24).
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "SearchParameters".
 */
export interface SearchParameters {
  layover_bands: string[];
  max_layover_min: number;
  min_connection_by_hub: {
    [k: string]: number;
  };
  min_connection_min: number;
  min_connection_partner_min: number;
  min_sample_days: number;
  on_time_minutes: number;
  partners: string[][];
  pool_min_days: number;
  pool_min_itineraries: number;
  small_sample_floor: number;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "ShowcaseIndex".
 */
export interface ShowcaseIndex {
  airports: AirportInfo[];
  assumptions: Assumptions;
  attribution: Attribution[];
  balance: Balance;
  coverage: Coverage;
  definitions: Definition[];
  landing: LandingRef;
  manifest: ManifestRef;
  period: DataPeriod;
  routes: RouteSummary[];
  schema_version: string;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "ShowcaseManifest".
 */
export interface ShowcaseManifest {
  code_version: string;
  config_sha256: string;
  git_commit: string;
  notes_sha256: string;
  outputs: {
    [k: string]: string;
  };
  packages: {
    [k: string]: string;
  };
  run: {
    [k: string]: unknown;
  };
  sources: SourceRecord[];
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "SourceRecord".
 */
export interface SourceRecord {
  name: string;
  pinned: boolean;
  sha256: string;
}
/**
 * A route's itineraries with small-sample feedback (browse rows, specs/008).
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "SmallSamples".
 */
export interface SmallSamples {
  data_version: DataVersion;
  items: {
    [k: string]: SmallSample;
  };
  parameters: SearchParameters;
  route_id: string;
}
/**
 * An itinerary's connection feasibility at one transfer time (the shared rule of
 * ``shared/test-cases/slack-feasibility.json``).
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "TransferRate".
 */
export interface TransferRate {
  boarding_cutoff_min: number;
  count_feasible: number;
  data_version: DataVersion;
  definition_key: "connection_feasibility";
  itinerary_id: string;
  paired_days: number;
  period: DataPeriod;
  rate: number | null;
  route_id: string;
  status: "ok" | "insufficient_data";
  transfer_min: number;
}
/**
 * One of a trip's two connections, on the trip's own paired days. ``count_feasible`` and
 * ``rate``: this connection alone. ``failed_here``: days that failed at it first.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "TwoStopConnection".
 */
export interface TwoStopConnection {
  airport: string;
  count_feasible: number;
  failed_here: number;
  layover_min: number;
  min_connection_min: number;
  rate: number | null;
}
/**
 * One flight of a trip: its usual number and the usual schedule's local times.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "TwoStopLeg".
 */
export interface TwoStopLeg {
  airline: string;
  arr_local_min: number;
  dep_local_min: number;
  dest: string;
  flight_number: string;
  origin: string;
  share_of_days: number;
}
/**
 * A lookup of three flight numbers.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "TwoStopLookup".
 */
export interface TwoStopLookup {
  data_version: DataVersion;
  date: string | null;
  date_in_period: boolean | null;
  definition: string;
  /**
   * @minItems 3
   * @maxItems 3
   */
  flights: [FlightRef, FlightRef, FlightRef];
  history_month: string | null;
  /**
   * @maxItems 50
   */
  matches: TwoStopMatch[];
  outcome: "found" | "number_not_in_data" | "no_covered_trip" | "not_on_date";
  parameters: TwoStopParameters;
  period: DataPeriod;
  records: FlightRecords[];
  total_matches: number;
  travel_order: string[] | null;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "TwoStopMatch".
 */
export interface TwoStopMatch {
  /**
   * @minItems 3
   * @maxItems 3
   */
  number_shares: [number, number, number];
  numbers_on_date: boolean | null;
  on_date: ("connected" | "not_counted" | "outside_data" | "not_connected") | null;
  trip: TwoStopTrip;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "TwoStopTrip".
 */
export interface TwoStopTrip {
  arr_day_offset: number;
  cancelled_days: number;
  /**
   * @minItems 2
   * @maxItems 2
   */
  connections: [TwoStopConnection, TwoStopConnection];
  count_worked: number;
  diverted_days: number;
  excluded_quality: number;
  itinerary_id: string;
  /**
   * @minItems 3
   * @maxItems 3
   */
  legs: [TwoStopLeg, TwoStopLeg, TwoStopLeg];
  months: TwoStopMonth[];
  paired_days: number;
  rate: number | null;
  route_id: string;
  sold_passengers: number;
  status: "ok" | "insufficient_data";
  travel_min: number;
}
/**
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "TwoStopMonth".
 */
export interface TwoStopMonth {
  count_worked: number;
  month: string;
  paired_days: number;
  rate: number | null;
}
/**
 * The rules of two-stop trips, published with the data (FR-014). The connection rules are
 * the one-stop ones.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "TwoStopParameters".
 */
export interface TwoStopParameters {
  boarding_cutoff_min: number;
  min_sample_days: number;
  min_sold_passengers: number;
  month_min_days: number;
  recurrence_threshold: number;
}
/**
 * The covered two-stop trips between two airports, the most reliable first.
 *
 * This interface was referenced by `Showcase`'s JSON-Schema
 * via the `definition` "TwoStopRoute".
 */
export interface TwoStopRoute {
  data_version: DataVersion;
  definition: string;
  parameters: TwoStopParameters;
  period: DataPeriod;
  route_id: string;
  total: number;
  /**
   * @maxItems 50
   */
  trips: TwoStopTrip[];
}
