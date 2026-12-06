"""Exercise the actual command path against the guarded test database."""
from contextlib import asynccontextmanager
from tests.conftest import requires_db
from tests.test_disposition_data_quality import mod, _world, _spec, _snapshot


@requires_db
async def test_cli_evidence_failure_never_commits_dispositions(db_session, tmp_path, monkeypatch) -> None:
    _rows, spec = await _world(db_session)
    entries = mod.load_entries(_spec(tmp_path, spec))
    await db_session.commit()
    before = await _snapshot(db_session)

    @asynccontextmanager
    async def borrowed():
        yield db_session

    async def failed_evidence(*_args):
        return 1

    monkeypatch.setattr("app.db.get_sessionmaker", lambda: borrowed)
    monkeypatch.setattr(mod, "load_entries", lambda: entries)
    monkeypatch.setattr(mod, "evidence", failed_evidence)
    assert await mod.run(["--apply", "--evidence"]) == 1
    assert await _snapshot(db_session) == before


@requires_db
async def test_cli_dry_run_and_apply_follow_the_explicit_flag(db_session, tmp_path, monkeypatch) -> None:
    _rows, spec = await _world(db_session)
    entries = mod.load_entries(_spec(tmp_path, spec))
    await db_session.commit()

    @asynccontextmanager
    async def borrowed():
        yield db_session

    monkeypatch.setattr("app.db.get_sessionmaker", lambda: borrowed)
    monkeypatch.setattr(mod, "load_entries", lambda: entries)
    before = await _snapshot(db_session)
    assert len(before) == 5
    assert await mod.run([]) == 0
    assert await _snapshot(db_session) == before
    assert await mod.run(["--apply"]) == 0
    after = await _snapshot(db_session)
    assert len(after) == 5
    assert sorted(row[0].value for row in after.values()) == ["dismissed", "needs_review", "needs_review", "needs_review", "resolved"]
    assert await mod.run(["--apply"]) == 0
    assert await _snapshot(db_session) == after
