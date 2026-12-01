"""Read-only access and startup checks (specs/006 data-model.md, Validation)."""

from __future__ import annotations

import shutil
from pathlib import Path

import duckdb
import pytest

from travelcheck_api.store import Store, StoreError


def test_store_reads_meta_routes_and_documents(fixture_db: Path) -> None:
    store = Store.open(fixture_db)
    try:
        assert store.meta.data_version.code_version
        assert store.route_ids()[0] < store.route_ids()[-1]
        assert "LIT-LGA" in store.route_ids()
        assert store.exists("LIT-BOS")
        assert not store.exists("LAX-LGA")
        gz = store.document_gz("LIT-LGA")
        assert gz is not None
        assert gz[:2] == b"\x1f\x8b"
        assert store.document("LIT-LGA") is not None
        assert store.document_gz("XXX-YYY") is None
        listed = store.covered_routes()
        assert [r.route_id for r in listed] == store.route_ids()
        assert {r.route_id for r in listed if r.showcase} == {
            p.stem
            for p in (Path(__file__).resolve().parents[2] / "site-data/showcase/routes").glob(
                "*.json"
            )
        }
    finally:
        store.close()


def test_startup_check_refuses_a_bad_document(fixture_db: Path, tmp_path: Path) -> None:
    broken = tmp_path / "broken.duckdb"
    shutil.copy(fixture_db, broken)
    con = duckdb.connect(str(broken))
    con.execute("UPDATE routes SET itinerary_count = 99 WHERE route_id = 'LIT-LGA'")
    con.close()
    with pytest.raises(StoreError, match="LIT-LGA"):
        Store.open(broken)


def test_missing_database_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(StoreError, match="not found"):
        Store.open(tmp_path / "none.duckdb")


def test_store_uses_one_thread(fixture_db: Path) -> None:
    store = Store.open(fixture_db)
    try:
        [(threads,)] = store._con.execute("SELECT current_setting('threads')").fetchall()  # pyright: ignore[reportPrivateUsage]
    finally:
        store.close()
    assert int(threads) == 1
