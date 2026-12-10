"""Ops 16: scripts/prod_db.py builds the production URL from its parts and prints nothing secret.

No database: every test is pure, or runs a local child process. Expected values are literals.
The 2026-12-01 outage this guards against: a hand-built URL put the password where the
project ref goes, and tracebacks printed credentials into a chat.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "prod_db.py"
_spec = importlib.util.spec_from_file_location("prod_db", _PATH)
prod_db = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(prod_db)

REF = "abcdefghij0123456789"  # 20 lowercase letters/digits, like a real project ref
PASSWORD = "p@ss:w/rd"  # every character that broke a hand-built URL


def test_the_password_is_escaped_so_it_cannot_end_the_user_part() -> None:
    built = prod_db.url(REF, PASSWORD)
    assert built == (
        "postgresql+asyncpg://postgres.abcdefghij0123456789:p%40ss%3Aw%2Frd"
        "@aws-0-us-east-1.pooler.supabase.com:5432/postgres"
    )
    parsed = urlsplit(built)
    assert (parsed.username, parsed.hostname, parsed.port) == (
        "postgres.abcdefghij0123456789",
        "aws-0-us-east-1.pooler.supabase.com",
        5432,
    )


@pytest.mark.parametrize(
    ("ref", "password", "reason"),
    [
        ("MQYp9avBhmBBBTB9", "secret", "20-character project ref (got 16"),  # the outage: a password in the ref slot
        ("ABCDEFGHIJ0123456789", "secret", "20-character project ref (got 20"),  # refs are lowercase
        (REF, "", "SUPABASE_DB_PASSWORD is empty"),
    ],
)
def test_bad_parts_stop_before_any_connection_and_name_neither(ref: str, password: str, reason: str) -> None:
    with pytest.raises(SystemExit) as stop:
        prod_db.parts({"SUPABASE_PROJECT_REF": ref, "SUPABASE_DB_PASSWORD": password})
    message = str(stop.value)
    assert reason in message
    assert ref not in message
    assert (password not in message) or password == ""


def test_masking_hides_the_password_raw_and_escaped_and_the_ref() -> None:
    mask = prod_db.masker(REF, PASSWORD)
    text = "user postgres.abcdefghij0123456789 pw p@ss:w/rd escaped p%40ss%3Aw%2Frd"
    assert mask(text) == "user postgres.*** pw *** escaped ***"


def test_a_child_process_printing_the_url_is_masked(capsys: pytest.CaptureFixture[str]) -> None:
    # The child prints the very URL it was given, as a traceback would.
    code = prod_db.run(
        [sys.executable, "-c", "import os, sys; print(os.environ['DATABASE_URL']); sys.exit(3)"],
        Path.cwd(), REF, PASSWORD,
    )
    out = capsys.readouterr().out
    assert code == 3
    assert out == (
        "postgresql+asyncpg://postgres.***:***@aws-0-us-east-1.pooler.supabase.com:5432/postgres\n"
        "exit=3\n"
    )


def test_recanonicalize_runs_the_stored_facts_script_on_production(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[list[str], object]] = []
    monkeypatch.setattr(prod_db, "parts", lambda: (REF, PASSWORD))
    monkeypatch.setattr(prod_db, "run", lambda cmd, cwd, ref, pw: calls.append((cmd, cwd)) or 0)
    with pytest.raises(SystemExit) as stop:
        prod_db.main(["recanonicalize", "--yes"])
    assert stop.value.code == 0
    cmd, cwd = calls[0]
    assert cmd[1].endswith("scripts/recanonicalize.py")
    assert len(cmd) == 2  # every issuer, no network flag
    assert str(cwd).endswith("backend")


def test_reverse_dcf_materializes_from_stored_facts_on_production(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[list[str], object]] = []
    monkeypatch.setattr(prod_db, "parts", lambda: (REF, PASSWORD))
    monkeypatch.setattr(prod_db, "run", lambda cmd, cwd, ref, pw: calls.append((cmd, cwd)) or 0)
    with pytest.raises(SystemExit) as stop:
        prod_db.main(["reverse-dcf", "--yes"])
    assert stop.value.code == 0
    cmd, cwd = calls[0]
    assert cmd[1:] == ["-m", "valuation"]  # the same module as `make reverse-dcf`, no network
    assert str(cwd).endswith("backend")


@pytest.mark.parametrize("action", ["brands", "segments"])
def test_brands_and_segments_materialize_from_stored_facts_on_production(
    action: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both tables are served only for the current mapping version, so a mapping bump
    needs them rebuilt on production as well (Ops 43 review)."""
    calls: list[tuple[list[str], object]] = []
    monkeypatch.setattr(prod_db, "parts", lambda: (REF, PASSWORD))
    monkeypatch.setattr(prod_db, "run", lambda cmd, cwd, ref, pw: calls.append((cmd, cwd)) or 0)
    with pytest.raises(SystemExit) as stop:
        prod_db.main([action, "--yes"])
    assert stop.value.code == 0
    cmd, cwd = calls[0]
    assert cmd[1:] == ["-m", action]  # the same module as `make brands` / `make segments`
    assert str(cwd).endswith("backend")


@pytest.mark.parametrize(
    "action", ["migrate", "recanonicalize", "rescore", "reverse-dcf", "brands", "segments", "github-secret"]
)
def test_a_write_refuses_without_yes_before_reading_any_credential(
    action: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SUPABASE_PROJECT_REF", raising=False)
    monkeypatch.delenv("SUPABASE_DB_PASSWORD", raising=False)
    with pytest.raises(SystemExit) as stop:
        prod_db.main([action])
    assert str(stop.value) == f"'{action}' writes to PRODUCTION. Re-run with YES=1."


@pytest.mark.parametrize(("argv", "applies"), [(["dq-dispositions"], False), (["dq-dispositions", "--yes"], True)])
def test_dq_dispositions_lists_by_default_and_writes_only_with_yes(
    argv: list[str], applies: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(prod_db, "parts", lambda: (REF, PASSWORD))
    monkeypatch.setattr(prod_db, "run", lambda cmd, cwd, ref, pw: calls.append(cmd) or 0)
    with pytest.raises(SystemExit) as stop:
        prod_db.main(argv)
    assert stop.value.code == 0
    assert calls[0][1].endswith("scripts/disposition_data_quality.py")
    assert ("--apply" in calls[0]) is applies


@pytest.mark.parametrize(("argv", "applies"), [(["filing-documents"], False), (["filing-documents", "--yes"], True)])
def test_filing_documents_lists_by_default_and_writes_only_with_yes(
    argv: list[str], applies: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(prod_db, "parts", lambda: (REF, PASSWORD))
    monkeypatch.setattr(prod_db, "run", lambda cmd, cwd, ref, pw: calls.append(cmd) or 0)
    with pytest.raises(SystemExit) as stop:
        prod_db.main(argv)
    assert stop.value.code == 0
    assert calls[0][1].endswith("scripts/filing_documents.py")
    assert ("--apply" in calls[0]) is applies
    # Production never fetches EDGAR itself: it applies the snapshot verified on dev.
    assert "--fetch" not in calls[0]


_ROOT = _PATH.parents[1]


def test_the_migrations_are_found_from_backend_as_render_runs_them(monkeypatch: pytest.MonkeyPatch) -> None:
    # Render's root dir is backend/; before Ops 16 alembic.ini's paths resolved from the
    # current directory, so `alembic -c ../alembic.ini` there found no migrations.
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    monkeypatch.chdir(_ROOT / "backend")
    script = ScriptDirectory.from_config(Config(str(_ROOT / "alembic.ini")))
    assert Path(script.dir) == _ROOT / "db" / "migrations"
    assert script.get_current_head() is not None


def test_render_migrates_before_it_serves() -> None:
    import yaml

    service = yaml.safe_load((_ROOT / "render.yaml").read_text())["services"][0]
    assert service["startCommand"] == (
        "uv run --no-dev alembic -c ../alembic.ini upgrade head && "
        "uv run --no-dev uvicorn app.main:app --host 0.0.0.0 --port $PORT"
    )


def test_an_unknown_action_prints_the_usage() -> None:
    with pytest.raises(SystemExit) as stop:
        prod_db.main(["drop"])
    assert "make prod-check" in str(stop.value)
