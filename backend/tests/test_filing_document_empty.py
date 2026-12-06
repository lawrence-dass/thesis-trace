"""Independent negative controls for the filing-document backfill."""
from contextlib import asynccontextmanager


from tests.conftest import requires_db
from tests.test_filing_documents import KO_2025, _issuer, _snapshot_module


def _borrow(monkeypatch, session):
    @asynccontextmanager
    async def borrowed():
        yield session
    monkeypatch.setattr("app.db.get_sessionmaker", lambda: borrowed)


@requires_db
async def test_empty_backfill_fails_with_a_named_verdict(db_session, monkeypatch, capsys):
    mod = _snapshot_module()
    _borrow(monkeypatch, db_session)
    monkeypatch.setattr(mod, "load_snapshot", lambda: {})
    assert await mod.run([]) == 1
    assert "FAIL" in capsys.readouterr().out


@requires_db
async def test_invalid_snapshot_is_a_named_failure_not_a_crash(db_session, monkeypatch, capsys):
    await _issuer(db_session, "0000021344", "KO", KO_2025)
    await db_session.commit()
    mod = _snapshot_module()
    _borrow(monkeypatch, db_session)
    def invalid():
        raise ValueError("invalid snapshot")
    monkeypatch.setattr(mod, "load_snapshot", invalid)
    try:
        result = await mod.run([])
    except ValueError:
        result = "crash"
    assert result == 1
    assert "FAIL filing documents: ValueError" in capsys.readouterr().out
