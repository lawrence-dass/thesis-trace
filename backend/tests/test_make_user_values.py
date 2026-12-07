"""No value typed after `make <target>` can run as code (Ops 35 review, 2026-12-07).

`Bash(make *)` pre-approves every target, so a crafted value would run WITHOUT a
prompt. Two holes were closed together: Make expanded `$(shell ...)` inside a value,
and recipes pasted `$(ARGS)` into their command text. The old `safe` guard was itself
exploitable: it pasted the value into its own `case '...'` and refusal message.

Each probe runs the real Makefile in an empty project, with inert stand-ins for every
program a recipe calls (they only print their arguments), and tries to create a marker
file. The marker must never appear.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STUBS = ("uv", "docker", "npm", "python3")


def _make(tmp_path: Path, target: str, **values: str) -> subprocess.CompletedProcess[str]:
    (tmp_path / "backend").mkdir(exist_ok=True)
    (tmp_path / "frontend").mkdir(exist_ok=True)
    (tmp_path / ".env").write_text("")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name in STUBS:
        stub = bin_dir / name
        stub.write_text(f"#!/bin/sh\nprintf '{name.upper()}_ARG=<%s>\\n' \"$@\"\n")
        stub.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in {"ARGS", "F", "T", "Q", "M", "YES", "APPLY"}}
    env["PATH"] = f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"
    return subprocess.run(
        ["make", "--no-print-directory", "-f", str(ROOT / "Makefile"), target,
         *(f"{k}={v}" for k, v in values.items())],
        cwd=tmp_path, env=env, capture_output=True, text=True, check=False,
    )


def _attacks(marker: Path) -> dict[str, str]:
    return {
        "semicolon": f"x; touch {marker}",
        "quote_breakout": f"x'; touch {marker}; '",
        "double_quote_breakout": f'x"; touch {marker}; "',
        "backtick": f"x`touch {marker}`",
        "dollar_paren": f"x$$(touch {marker})",
        "make_shell": f"$(shell touch {marker})",
        "newline": f"x\ntouch {marker}",
    }


# (target, the value under attack, benign values the target also needs)
CASES = [
    ("pipeline", "ARGS", {}),
    ("rescore", "ARGS", {}),
    ("test", "ARGS", {}),
    ("test-one", "T", {}),
    ("py", "F", {}),
    ("py", "ARGS", {"F": "script.py"}),
    ("dq-dispositions", "ARGS", {}),
    ("dq-dispositions", "APPLY", {}),
    ("permissions-audit", "ARGS", {}),
    ("psql", "Q", {}),
    ("migration", "M", {}),
    ("prod-migrate", "YES", {}),
    ("prod-dq-dispositions", "YES", {}),
    ("api", "API_PORT", {}),
    ("web", "WEB_PORT", {}),
]


@pytest.mark.parametrize("attack", list(_attacks(Path("m"))))
@pytest.mark.parametrize(("target", "name", "others"), CASES, ids=[f"{t}-{n}" for t, n, _ in CASES])
def test_no_user_value_runs_as_code(tmp_path, target, name, others, attack) -> None:
    (tmp_path / "script.py").write_text("")
    marker = tmp_path / "MARKER"
    result = _make(tmp_path, target, **others, **{name: _attacks(marker)[attack]})
    assert not marker.exists(), f"{target} {name} {attack}: ran as code\n{result.stdout}{result.stderr}"


def test_the_guard_refuses_without_echoing_the_value(tmp_path) -> None:
    result = _make(tmp_path, "pipeline", ARGS="NVDA`echo OPS35_ECHO`")
    assert result.returncode != 0
    assert result.stdout.splitlines() == ["refusing: ARGS, F or T contains a shell metacharacter"]


def test_sql_with_quotes_reaches_psql_unchanged(tmp_path) -> None:
    result = _make(tmp_path, "psql", Q="select 'a; b' as \"x\"")
    assert result.returncode == 0, result.stderr
    assert "DOCKER_ARG=<select 'a; b' as \"x\">" in result.stdout.splitlines()


def test_a_pytest_node_id_with_brackets_is_passed_whole(tmp_path) -> None:
    result = _make(tmp_path, "pipeline", ARGS="tests/test_x.py::test_y[a-b] NVDA")
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[-2:] == ["UV_ARG=<tests/test_x.py::test_y[a-b]>", "UV_ARG=<NVDA>"]


def test_the_production_gate_still_refuses_without_yes(tmp_path) -> None:
    result = _make(tmp_path, "prod-migrate")
    assert result.returncode != 0
    assert "writes to PRODUCTION: re-run as make prod-migrate YES=1" in result.stdout
    assert "UV_ARG=" not in result.stdout


@pytest.mark.parametrize(("values", "port"), [({}, "8001"), ({"API_PORT": "8011"}, "8011")])
def test_the_api_port_default_survives_and_can_be_overridden(tmp_path, values, port) -> None:
    """The literal-value block defines every user value, so a `?=` default placed after
    it would never apply; the defaults sit above it."""
    result = _make(tmp_path, "api", **values)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[-3:] == ["UV_ARG=<--port>", f"UV_ARG=<{port}>", "UV_ARG=<--reload>"]
