# Implementation Plan: More Data

**Branch**: `011-more-data` | **Date**: 2026-12-16 | **Spec**: [spec.md](spec.md) | **Research**: [research.md](research.md)

## Summary

Rebuild all results on November 2025 to October 2026, through every airport where connections are sold. Each source gets its own period in the configuration. The dated one-stop answer gains the four states of the two-stop answer.

## Technical Context

Unchanged: Python 3.13, DuckDB and Pydantic in `pipeline/`; FastAPI in `api/`; React, Vite and TypeScript in `web/`. No new dependency.

**Constraints**: database below 1 GB, service below 512 MB, 95% of requests within 100 ms locally.

## Constitution Check

| Principle | Result |
|---|---|
| I Honest numbers | Pass. One period for every rate; the tickets' own period is stated and gives no rate; thin samples unchanged; FR-010 removes a misleading text |
| II Tests | Pass. Each change comes with its tests; fixtures stay synthetic and offline |
| III Scope | Pass. Only data, coverage and the deferred corrections |
| IV One contract | Pass. The Pydantic models change first; schemas and types are generated |
| V Accessible | Pass. New texts use existing components; the suites run again |
| VI Simple | Pass. One list of airports replaces another; no new stage |

ADR-0013 rule 3 is revised by a new ADR-0020 (source periods, any connecting airport).

## Structure

| Part | Change |
|---|---|
| `config/phase1.toml`, `config.py` | `[period]` of any 12 months; `[sources.db1b] quarters`; `[sources.t100] start, end`; `[search]`; `[two_stop]` |
| `cli.py` | `acquire` and `prepare` take each source's own period |
| `stages.py`, `serve_stage.py` | Build through `connecting` |
| `fallbacks.py`, `two_stop.py` | Parameters from the configuration; reason `not_sold` for airports without sold connections |
| `serve_search.py`, `api_models.py` | Masks and states of a dated one-stop answer; schema 1.4.0 |
| `api/` | States, the reason, two equal numbers |
| `web/src/search/` | Texts, two equal numbers |
| `config/disruption_notes.toml` | Events of the new period |
| `site-data/`, `api/data.lock.json` | Rebuilt |
| `docs/` | ADR-0020, methodology, roadmap, README |

## Order

1. Configuration and building rules, with tests (US1, US2).
2. Dated answers (US3).
3. Disruption notes, then one full rebuild.
4. Examples, texts, screenshots, documents.
5. Publish the database, reviews, merge, live check.

The rebuild comes after all code that affects the data, because it takes hours and the code version is part of the data version.
