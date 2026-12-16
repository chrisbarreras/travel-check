// Airline codes and names the paste box recognizes (specs/007-route-search research R6).

/** The marketing airlines in the on-time data, with the names people write. */
export const DATA_AIRLINES: Readonly<Record<string, readonly string[]>> = {
  AA: ["american"],
  AS: ["alaska"],
  B6: ["jetblue", "jet blue"],
  DL: ["delta"],
  F9: ["frontier"],
  G4: ["allegiant"],
  HA: ["hawaiian"],
  NK: ["spirit"],
  UA: ["united"],
  WN: ["southwest"],
};

/** Regional airlines that fly for the airlines above under those airlines' numbers. */
export const REGIONAL_OPERATORS: ReadonlySet<string> = new Set([
  "9E",
  "C5",
  "G7",
  "MQ",
  "OH",
  "OO",
  "PT",
  "QX",
  "YV",
  "YX",
  "ZW",
]);

/**
 * Other airlines whose numbers appear on bookings, often as codeshares on U.S. flights. They
 * are read so the page can say the number is not in the U.S. on-time data. Codes that are also
 * common text (AM for times, LA for Louisiana, ET for Eastern Time) are left out.
 */
const OTHER_AIRLINES = [
  "AC",
  "AF",
  "AV",
  "AY",
  "AZ",
  "BA",
  "CX",
  "EI",
  "EK",
  "EY",
  "IB",
  "JL",
  "KE",
  "KL",
  "LH",
  "LX",
  "MX",
  "NH",
  "NZ",
  "OS",
  "QF",
  "QR",
  "SK",
  "SN",
  "SQ",
  "SY",
  "TK",
  "TP",
  "VA",
  "VS",
  "WS",
  "XP",
];

export const KNOWN_CODES: ReadonlySet<string> = new Set([
  ...Object.keys(DATA_AIRLINES),
  ...REGIONAL_OPERATORS,
  ...OTHER_AIRLINES,
]);

/** Lower-case name → code, longest names first so "jet blue" wins over a shorter match. */
export const NAME_CODES: readonly (readonly [string, string])[] = Object.entries(DATA_AIRLINES)
  .flatMap(([code, names]) => names.map((n) => [n, code] as const))
  .sort((a, b) => b[0].length - a[0].length);
