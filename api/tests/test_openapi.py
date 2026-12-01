"""The committed OpenAPI document is generated, and --check catches a stale one (FR-019)."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.openapi import TARGET, document, main


def test_committed_document_is_current() -> None:
    assert main(["--check"]) == 0


def test_check_fails_on_a_stale_document(tmp_path: Path) -> None:
    stale = tmp_path / "api.openapi.json"
    stale.write_bytes(document().replace(b"Travel Check API", b"Old API"))
    assert main(["--check"], stale) == 1
    assert main([], stale) == 0
    assert main(["--check"], stale) == 0


def test_document_names_the_response_models() -> None:
    schemas = json.loads(TARGET.read_text(encoding="utf-8"))["components"]["schemas"]
    for name in ("Health", "ApiError"):
        assert name in schemas
