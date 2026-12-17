# Contract: Configuration changes (`config/phase1.toml`)

Extends [002's configuration contract](../../002-showcase-data-pipeline/contracts/config.md). Keys not listed here are unchanged.

```toml
[period]                      # any 12 full months in a row; every on-time result uses them
start = "2025-11"
end = "2026-10"

[sources.db1b]
quarters = ["2024-3", "2024-4", "2025-1", "2025-2"]   # four quarters in a row; only decides which routings are included

[sources.t100]
period = { start = "2025-09", end = "2026-08" }       # 12 full months; only for the score of the main hubs

[search]                      # published with the data (FR-008)
small_sample_floor = 5        # days; below it no outcome is shown
on_time_minutes = 15
pool_min_itineraries = 3
pool_min_days = 30

[two_stop]
min_sold_passengers = 10      # sampled passengers per routing with three flights
```

## Rules

- Every source's period is in the manifest, in the name of its files: `ontime/2026-10`, `db1b/2025-2`, `t100/2025-09_2026-08` (FR-004).
- Every source file has a pinned checksum. A missing or different file stops the run.
- `[hubs]` still selects the main hubs, which the report describes. They choose nothing: the examples come from every connecting airport (D56). One-stop trips are built through every airport with a routing that reaches `itineraries.min_sold_passengers` (FR-005). The list is in `hub_selection.json` under `connecting`.
- The two-stop sold minimum is applied when the trips are built, not when the sold routings are written. Changing it needs no files deleted.
- `config/disruption_notes.toml` is checked against `[period]`: an event outside it is refused.
