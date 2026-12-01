"""Write, or with --check compare, shared/schemas/api.openapi.json (specs/006 research R5).

The OpenAPI document is generated from the app, whose models are the pipeline's Pydantic
models, so it cannot drift from the code. CI runs ``--check``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from travelcheck_api.app import create_app
from travelcheck_api.settings import Settings

REPO = Path(__file__).resolve().parents[2]
TARGET = REPO / "shared" / "schemas" / "api.openapi.json"


def document() -> bytes:
    """The OpenAPI document's committed bytes: sorted keys, two-space indent, final LF."""
    spec = create_app(Settings(database=Path("unused.duckdb"))).openapi()
    return (json.dumps(spec, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def main(argv: list[str], target: Path = TARGET) -> int:
    data = document()
    if "--check" in argv:
        if not target.exists() or target.read_bytes() != data:
            print(f"{target} is stale: run `uv run python scripts/openapi.py`", file=sys.stderr)
            return 1
        print(f"{target.name} is up to date")
        return 0
    target.write_bytes(data)
    print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
