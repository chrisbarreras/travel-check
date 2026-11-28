"""The transfer-time rate (specs/006 US4, FR-006): the pipeline's own rule, so the API, the
pipeline and the browser give the same answer from the same daily series."""

from __future__ import annotations

from collections.abc import Sequence

from flight_pipeline.showcase.slider import Recomputed, recompute


def transfer_rate(
    slack_min: Sequence[int | None],
    outcome: str,
    *,
    transfer_min: int,
    boarding_cutoff_min: int,
    min_sample_days: int,
) -> Recomputed:
    """Feasible days at ``transfer_min`` (``shared/test-cases/slack-feasibility.json``)."""
    return recompute(slack_min, outcome, transfer_min, boarding_cutoff_min, min_sample_days)
