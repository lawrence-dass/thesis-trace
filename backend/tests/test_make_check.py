"""`make check` (scripts/check.sh): the five pre-review checks in one command.

Run against a stub Makefile whose five targets print the real tools' output shapes, so the
test pins what the summary says without running the real suites.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

# Each stub prints its tool's real success or failure shape and records that it ran.
STUB_MAKEFILE = """\
check:
\t@bash scripts/check.sh
test:
\t@echo test >> ran
\t@echo "1485 passed, 1 warning in 95.53s (0:01:35)"
lint:
\t@echo lint >> ran
\t@echo "All checks passed!"
web-test:
\t@echo web-test >> ran
\t@echo " Test Files  43 passed (43)"
\t@echo "      Tests  444 passed (444)"
web-lint:
\t@echo web-lint >> ran
\t@echo "npm notice run eslint ."
web-types:
\t@echo web-types >> ran
\t@echo "app/zz.ts(1,14): error TS2322: Type 'string' is not assignable to type 'number'."
\t@echo "app/zz.ts(2,14): error TS2322: Type 'string' is not assignable to type 'number'."
\t@exit 2
"""


def run_check(tmp_path, makefile=STUB_MAKEFILE, *, make_args=()):
    (tmp_path / "scripts").mkdir()
    shutil.copyfile(ROOT / "scripts/check.sh", tmp_path / "scripts/check.sh")
    (tmp_path / "Makefile").write_text(makefile)
    # Standalone invocation even when pytest itself was launched by make test ARGS=...
    inherited = {"ARGS", "PYTEST_ADDOPTS", "MAKEFLAGS", "MAKEOVERRIDES", "MFLAGS", "GNUMAKEFLAGS"}
    env = {key: value for key, value in os.environ.items() if key not in inherited}
    return subprocess.run(
        ["make", "check", *make_args], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30,
    )


def summary(stdout):
    return stdout.split("== make check ==\n", 1)[1].splitlines()[:5]


@pytest.mark.parametrize("test_filter", ["ARGS=tests/test_one.py", "PYTEST_ADDOPTS=-k smoke"])
def test_make_check_refuses_test_filters(tmp_path, test_filter):
    result = run_check(tmp_path, make_args=(test_filter,))

    assert result.returncode != 0
    assert "Refusing filtered make check." in result.stderr
    assert not (tmp_path / "ran").exists()


def test_runs_all_five_in_order_and_keeps_going_past_a_failure(tmp_path):
    result = run_check(tmp_path)

    assert (tmp_path / "ran").read_text().splitlines() == [
        "test", "lint", "web-test", "web-lint", "web-types",
    ]
    assert result.returncode != 0


def test_summary_reports_each_tools_own_count(tmp_path):
    result = run_check(tmp_path)

    assert summary(result.stdout) == [
        "test       pass  1485 passed, 1 warning",
        "lint       pass  All checks passed!",
        "web-test   pass  444 passed (444)",
        "web-lint   pass  clean",
        "web-types  FAIL  2 type errors",
    ]


def test_a_failure_prints_its_own_error_lines(tmp_path):
    result = run_check(tmp_path)

    failure = result.stdout.split("---- web-types:", 1)[1].split("\n----\n", 1)[0]
    assert "error TS2322" in failure
    # Only the failing check's log is printed, not a passing one's.
    assert "---- test:" not in result.stdout


def test_all_passing_exits_zero(tmp_path):
    passing = STUB_MAKEFILE.replace("\t@exit 2\n", "").replace(
        '\t@echo "app/zz.ts(1,14): error TS2322: Type \'string\' is not assignable to type \'number\'."\n', ""
    ).replace(
        '\t@echo "app/zz.ts(2,14): error TS2322: Type \'string\' is not assignable to type \'number\'."\n', ""
    )
    result = run_check(tmp_path, passing)

    assert result.returncode == 0
    assert summary(result.stdout)[4] == "web-types  pass  clean"
