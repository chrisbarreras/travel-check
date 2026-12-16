// Checks loaded data against the generated contract (FR-012; research R3).
import type {
  AirportList,
  ApiError,
  ApiRoute,
  Lookup,
  PairCoverage,
  RouteFile,
  SmallSamples,
  ShowcaseIndex,
  ShowcaseManifest,
  TwoStopLookup,
  TwoStopRoute,
} from "@contract";
import {
  type Validator,
  validateAirportList,
  validateApiError,
  validateApiRoute,
  validateLookup,
  validatePairCoverage,
  validateRouteFile,
  validateShowcaseIndex,
  validateShowcaseManifest,
  validateSmallSamples,
  validateTwoStopLookup,
  validateTwoStopRoute,
} from "./generated/validators.js";
import type { Result } from "./types";

function check<T>(validator: Validator, file: string, data: unknown): Result<T> {
  if (validator(data)) return { ok: true, value: data as T };
  const first = validator.errors?.[0];
  const detail = first
    ? `${first.instancePath || "/"} ${first.message ?? "is invalid"}`
    : "does not match the data contract";
  return { ok: false, error: { kind: "invalid", file, detail } };
}

export const checkIndex = (file: string, data: unknown): Result<ShowcaseIndex> =>
  check(validateShowcaseIndex, file, data);

export const checkRouteFile = (file: string, data: unknown): Result<RouteFile> =>
  check(validateRouteFile, file, data);

export const checkManifest = (file: string, data: unknown): Result<ShowcaseManifest> =>
  check(validateShowcaseManifest, file, data);

export const checkApiRoute = (file: string, data: unknown): Result<ApiRoute> =>
  check(validateApiRoute, file, data);

export const checkApiError = (file: string, data: unknown): Result<ApiError> =>
  check(validateApiError, file, data);

export const checkAirportList = (file: string, data: unknown): Result<AirportList> =>
  check(validateAirportList, file, data);

export const checkLookup = (file: string, data: unknown): Result<Lookup> =>
  check(validateLookup, file, data);

export const checkSmallSamples = (file: string, data: unknown): Result<SmallSamples> =>
  check(validateSmallSamples, file, data);

export const checkPairCoverage = (file: string, data: unknown): Result<PairCoverage> =>
  check(validatePairCoverage, file, data);

export const checkTwoStopLookup = (file: string, data: unknown): Result<TwoStopLookup> =>
  check(validateTwoStopLookup, file, data);

export const checkTwoStopRoute = (file: string, data: unknown): Result<TwoStopRoute> =>
  check(validateTwoStopRoute, file, data);
