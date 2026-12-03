"""The production segment_payloads schema equals the model, on the guarded test DB."""

from pathlib import Path

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, select

from app.models import CanonicalMemberFact, SegmentPayload
from segments.store import materialize_segment_payloads
from tests.conftest import requires_db
from tests.test_brand_figure_migration import _load
from tests.test_brand_figures import _cpb
from tests.test_segment_payloads import REVENUE, _payloads, _seg

MIGRATION = ("c4e8b1d93f27_add_segment_payloads.py", "e7b2c4a91f05")


async def _recreate_with_migration(db_session) -> None:
    migration = _load(*MIGRATION)
    connection = await db_session.connection()

    def roundtrip(sync_connection):
        migration.op = Operations(MigrationContext.configure(sync_connection))
        migration.downgrade()
        assert "segment_payloads" not in inspect(sync_connection).get_table_names()
        migration.upgrade()
        inspector = inspect(sync_connection)
        table = SegmentPayload.__table__
        columns = inspector.get_columns("segment_payloads")
        assert len(columns) == len(table.columns)
        for column in columns:
            model = table.columns[column["name"]]
            assert column["nullable"] == model.nullable
            assert str(column["type"].compile(dialect=sync_connection.dialect)) == str(
                model.type.compile(dialect=sync_connection.dialect)
            )
        assert {c["name"] for c in inspector.get_check_constraints("segment_payloads")} == {
            c.name for c in table.constraints if c.__class__.__name__ == "CheckConstraint"
        } == {"ck_segment_payloads_status"}
        assert {c["name"]: c["column_names"]
                for c in inspector.get_unique_constraints("segment_payloads")} == {
            "uq_segment_payloads_key": ["issuer_cik", "axis", "member_key",
                                        "canonical_concept", "fiscal_year", "mapping_version"],
        }
        assert {
            (tuple(fk["constrained_columns"]), fk["referred_table"], tuple(fk["referred_columns"]))
            for fk in inspector.get_foreign_keys("segment_payloads")
        } == {(("issuer_cik",), "issuers", ("cik",)),
              (("source_member_fact_id",), "canonical_member_facts", ("id",)),
              (("accession_number",), "filings", ("accession_number",))}
        indexes = [i for i in inspector.get_indexes("segment_payloads") if not i.get("duplicates_constraint")]
        assert [(i["name"], i["column_names"], i["unique"]) for i in indexes] == [
            ("ix_segment_payloads_issuer_cik", ["issuer_cik"], False),
        ]

    await connection.run_sync(roundtrip)


@requires_db
async def test_alembic_roundtrip_matches_the_model_and_keeps_filed_facts(db_session) -> None:
    accns = await _cpb(db_session, years=(2025,))
    source = _seg(accns[2025], REVENUE, "snacks", 2025, 100)
    db_session.add(source)
    await db_session.flush()
    source_id = source.id
    await materialize_segment_payloads(db_session, "0000016732")
    assert len(await _payloads(db_session)) == 1
    await _recreate_with_migration(db_session)
    assert len(await _payloads(db_session)) == 0  # derived: recomputable, so dropped
    sources = list((await db_session.execute(select(CanonicalMemberFact))).scalars().all())
    assert len(sources) == 1 and sources[0].id == source_id


@requires_db
async def test_fresh_upgrade_and_production_parent_only_add_the_segment_store(db_session) -> None:
    """Replay the entire graph in an empty schema on the guarded test database."""
    root = Path(__file__).resolve().parents[2]
    scripts = ScriptDirectory.from_config(Config(str(root / "alembic.ini")))
    # One head, whichever it is: a later migration must not break this test.
    assert len(scripts.get_heads()) == 1
    revisions = list(reversed(list(scripts.walk_revisions(head="c4e8b1d93f27"))))
    assert [r.revision for r in revisions[-2:]] == ["e7b2c4a91f05", "c4e8b1d93f27"]
    connection = await db_session.connection()

    def schema_signature(sync_connection):
        inspector = inspect(sync_connection)
        return {
            name: {
                "columns": [(c["name"], str(c["type"]), c["nullable"], c["default"])
                            for c in inspector.get_columns(name)],
                "indexes": [(i["name"], i["column_names"], i["unique"])
                            for i in inspector.get_indexes(name)],
                "pk": inspector.get_pk_constraint(name),
                "unique": inspector.get_unique_constraints(name),
                "checks": inspector.get_check_constraints(name),
                "foreign_keys": inspector.get_foreign_keys(name),
            }
            for name in inspector.get_table_names()
        }

    def upgrade(sync_connection):
        # A separate search path prevents create_all's public tables masking a
        # missing dependency in the migration graph. The fixture rolls back DDL.
        sync_connection.exec_driver_sql("CREATE SCHEMA segment_upgrade_probe")
        sync_connection.exec_driver_sql("SET LOCAL search_path TO segment_upgrade_probe")
        assert inspect(sync_connection).get_table_names() == []
        with Operations.context(MigrationContext.configure(sync_connection)):
            for revision in revisions[:-1]:
                revision.module.upgrade()
            before = schema_signature(sync_connection)
            assert "score_results" in before
            assert "segment_payloads" not in before
            revisions[-1].module.upgrade()
        after = schema_signature(sync_connection)
        assert set(after) - set(before) == {"segment_payloads"}
        assert {name: after[name] for name in before} == before
        assert after["segment_payloads"]["indexes"] == [
            ("ix_segment_payloads_issuer_cik", ["issuer_cik"], False),
            ("uq_segment_payloads_key", ["issuer_cik", "axis", "member_key",
                                        "canonical_concept", "fiscal_year", "mapping_version"], True),
        ]
        sync_connection.exec_driver_sql("SET LOCAL search_path TO public")
        sync_connection.exec_driver_sql("DROP SCHEMA segment_upgrade_probe CASCADE")

    await connection.run_sync(upgrade)
