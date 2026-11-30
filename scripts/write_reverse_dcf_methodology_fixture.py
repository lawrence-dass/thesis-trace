"""Regenerate the reverse DCF methodology fixture shared by backend and frontend tests.

    make py F=scripts/write_reverse_dcf_methodology_fixture.py

The fixture is the exact `/api/methodology/reverse_dcf` payload. The backend test
`test_reverse_dcf_methodology_fixture_matches_the_payload` fails when the spec changes
and this script has not been re-run; the frontend test renders the page section from
the fixture and fails when a published rationale is missing (Ops 10).
"""

from __future__ import annotations

import json
from pathlib import Path

from explanation.methodology import get_methodology

FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "frontend" / "app" / "methodology" / "[model]" / "reverseDcfMethodology.fixture.json"
)


def main() -> None:
    payload = {"state": "ok", **get_methodology("reverse_dcf")}
    FIXTURE.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {FIXTURE}")


if __name__ == "__main__":
    main()
