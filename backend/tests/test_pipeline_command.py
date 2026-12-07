"""The pipeline's command boundary, without credentials, database or network."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess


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
