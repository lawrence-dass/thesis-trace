"""The pipeline's command boundary, without credentials, database or network."""

from __future__ import annotations

import importlib
import os
from pathlib import Path
import runpy
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]


def _offline_make(tmp_path: Path, args: str) -> subprocess.CompletedProcess[str]:
    # Execute the real recipe in an empty project with an inert uv executable.
    # Even a broken argument guard cannot source real credentials or run Python.
    (tmp_path / "backend").mkdir()
    (tmp_path / ".env").write_text("")
    binary_dir = tmp_path / "bin"
    binary_dir.mkdir()
    stub = binary_dir / "uv"
    stub.write_text("#!/bin/sh\nprintf 'UV_ARG=<%s>\\n' \"$@\"\n")
    stub.chmod(0o755)
    return subprocess.run(
        ["make", "--no-print-directory", "-f", str(ROOT / "Makefile"), "pipeline", f"ARGS={args}"],
        cwd=tmp_path,
        env={**os.environ, "PATH": f"{binary_dir}{os.pathsep}{os.environ.get('PATH', '')}"},
        capture_output=True, text=True, check=False,
    )


def test_pipeline_rejects_shell_metacharacters_before_running_any_command(tmp_path) -> None:
    result = _offline_make(tmp_path, "NVDA; echo OPS35_UNSAFE_ARG")

    assert result.returncode != 0, result.stdout
    assert "refusing:" in result.stdout
    assert "UV_ARG=" not in result.stdout
    assert not any(line == "OPS35_UNSAFE_ARG" for line in result.stdout.splitlines())


def test_make_pipeline_forwards_both_named_tickers(tmp_path) -> None:
    result = _offline_make(tmp_path, "NVDA SHOP")

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "UV_ARG=<run>", "UV_ARG=<python>", "UV_ARG=<-m>", "UV_ARG=<pipeline.run>",
        "UV_ARG=<NVDA>", "UV_ARG=<SHOP>",
    ]


@pytest.mark.parametrize(("arguments", "expected", "exit_message"), [
    (["shop", "NVDA"], ["0001045810", "0001594805"], "Pipeline finished with failures"),
    ([], ["0001045810", "0001594805", "0000718940"], "Pipeline finished with failures"),
    (["NVDA", "ZZZZ"], [], "Not in the universe: ZZZZ"),
])
def test_pipeline_module_applies_ticker_arguments_before_fetching(
    monkeypatch, arguments, expected, exit_message,
) -> None:
    import app.db
    import ingestion.edgar
    import pipeline.universe

    # Load dependencies with the real universe before executing the CLI afresh;
    # their module-level metadata must not retain our small test universe.
    importlib.import_module("pipeline.run")
    # Run the actual __main__ block and main loop. The first provider boundary is
    # inert and fails each selected issuer before any session or later fetch opens.
    monkeypatch.setattr(app.db, "get_sessionmaker", lambda: object())
    monkeypatch.setattr(pipeline.universe, "PHASE1_UNIVERSE", [
        pipeline.universe.UniverseEntry("NVDA", "Nvidia", "0001045810"),
        pipeline.universe.UniverseEntry("SHOP", "Shopify", "0001594805"),
        pipeline.universe.UniverseEntry("BCE", "BCE", "0000718940"),
    ])
    fetched = []

    async def offline_fetch(cik):
        fetched.append(cik)
        raise RuntimeError("offline command-boundary probe")

    monkeypatch.setattr(ingestion.edgar, "fetch_company_facts", offline_fetch)
    monkeypatch.setattr(sys, "argv", ["pipeline.run", *arguments])
    monkeypatch.delitem(sys.modules, "pipeline.run", raising=False)
    with pytest.raises(SystemExit, match=exit_message):
        runpy.run_module("pipeline.run", run_name="__main__")
    assert fetched == expected
