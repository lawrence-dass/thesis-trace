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
