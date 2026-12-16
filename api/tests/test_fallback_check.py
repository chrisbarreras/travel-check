"""SC-001 on the fixture: every uncovered pair gets a reason and both records."""

from pathlib import Path

import pytest
from scripts.fallback_check import main


def test_every_fixture_pair_gets_a_reason(
    fixture_db: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(fixture_db), "--pairs", "200"]) == 0
    out = capsys.readouterr().out
    assert "pairs checked" in out
    assert "no_meeting_airport" in out
