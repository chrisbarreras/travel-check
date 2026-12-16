"""SC-002 on the fixture: every itinerary is found by its most common numbers."""

from pathlib import Path

from scripts.lookup_coverage import main, most_common


def test_every_fixture_itinerary_is_found(fixture_db: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert len(most_common(fixture_db)) > 100
    assert main([str(fixture_db)]) == 0
    assert "found by their most common numbers" in capsys.readouterr().out
