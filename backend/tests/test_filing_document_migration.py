"""Replay the feature's migration on the guarded test database, including downgrade."""
from pathlib import Path
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import inspect
from tests.conftest import requires_db


@requires_db
async def test_filing_document_migration_from_empty_and_roundtrip(db_session):
    root = Path(__file__).resolve().parents[2]
    scripts = ScriptDirectory.from_config(Config(str(root / "alembic.ini")))
    assert len(scripts.get_heads()) == 1  # no pin to today's head
    revisions = list(reversed(list(scripts.walk_revisions(head="e5b9a3c7d214"))))
    assert revisions[-1].down_revision == "d7a2f5b8c316"
    connection = await db_session.connection()

    def replay(conn):
        conn.exec_driver_sql("CREATE SCHEMA filing_document_migration_probe")
        conn.exec_driver_sql("SET LOCAL search_path TO filing_document_migration_probe")
        with Operations.context(MigrationContext.configure(conn)):
            for revision in revisions[:-1]:
                revision.module.upgrade()
            parent = [(c["name"], str(c["type"]), c["nullable"]) for c in inspect(conn).get_columns("filings")]
            tables = set(inspect(conn).get_table_names())
            revisions[-1].module.upgrade()
            assert set(inspect(conn).get_table_names()) == tables
            columns = {c["name"]: (str(c["type"]), c["nullable"]) for c in inspect(conn).get_columns("filings")}
            assert columns["primary_document"] == ("VARCHAR(256)", True)
            assert columns["is_inline_xbrl"] == ("BOOLEAN", True)
            assert len(columns) == len(parent) + 2
            assert all(columns[name] == (kind, nullable) for name, kind, nullable in parent)
            revisions[-1].module.downgrade()
            assert [(c["name"], str(c["type"]), c["nullable"]) for c in inspect(conn).get_columns("filings")] == parent
        conn.exec_driver_sql("DROP SCHEMA filing_document_migration_probe CASCADE")
        conn.exec_driver_sql("SET LOCAL search_path TO public")

    await connection.run_sync(replay)
