"""What each filer's "segment" means, stored as data (Story 13.5c).

Expected kinds are LITERALS here, never read from the spec, and every DB test
asserts the row COUNT before anything about the rows.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import insert, inspect, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Issuer, IssuerSegmentKind, SegmentPayload
from pipeline.universe import PHASE1_UNIVERSE
from segments.kinds import SEGMENT_KINDS, materialize_segment_kind, parse_segment_kinds
from tests.conftest import requires_db
from tests.test_brand_figure_migration import _load
from tests.test_brand_figures import _issuer

CPB, QSR, OTEX = "0000016732", "0001618756", "0001002638"
VERSION = "segment_kinds_v1"
# ticker -> (status, kind, reason_code): the story's AC 2, AC 3 and decision D-p.
EXPECTED = {
    "CPB": ("ok", "product_category", None),
    "ZTS": ("ok", "geography", None),
    "QSR": ("ok", "brand", None),
    "SHOP": ("insufficient_data", None, "no_segment_axis"),
    "CP": ("insufficient_data", None, "no_segment_axis"),
    "OTEX": ("insufficient_data", None, "single_generic_member"),
    "CCJ": ("insufficient_data", None, "out_of_scope_ifrs"),
    "BCE": ("insufficient_data", None, "out_of_scope_ifrs"),
    "SU": ("insufficient_data", None, "out_of_scope_ifrs"),
    "AAPL": ("insufficient_data", None, "not_reviewed"),
    "MSFT": ("insufficient_data", None, "not_reviewed"),
    "NVDA": ("insufficient_data", None, "not_reviewed"),
    "KO": ("insufficient_data", None, "not_reviewed"),
}


async def _kinds(session) -> list[IssuerSegmentKind]:
    query = select(IssuerSegmentKind).order_by(
        IssuerSegmentKind.issuer_cik, IssuerSegmentKind.kind_version
    )
    return list((await session.execute(query)).scalars().all())


# --- the loader (AC 4, 6) ----------------------------------------------------

VALID = """
kind_version: v
note: n
filers:
  "0000016732": {kind: product_category, note: n}
undeclared: {reason_code: not_reviewed, note: n}
"""
CPB_LINE = '"0000016732": {kind: product_category, note: n}'
AXES = {(CPB, "axis")}


def test_the_valid_spec_the_rejections_start_from_loads() -> None:
    assert parse_segment_kinds(VALID, AXES).for_issuer(CPB).kind == "product_category"


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        (CPB_LINE, '"0000000001": {kind: brand, note: n}', "has segment payloads but no kind"),
        (CPB_LINE, '"0000016732": {reason_code: not_reviewed, note: n}',
         "has segment payloads but no kind"),
        (CPB_LINE, '"0000016732": {kind: division, note: n}', "unknown kind"),
        (CPB_LINE, f'{CPB_LINE}\n  "0000000001": {{reason_code: because, note: n}}',
         "unknown reason_code"),
        (CPB_LINE, '"0000016732": {kind: brand, label: x, note: n}', "which no code reads"),
        (CPB_LINE, f"{CPB_LINE}\n  {CPB_LINE}", "declared twice"),
        (CPB_LINE, '"0000016732": {kind: brand, reason_code: not_reviewed, note: n}',
         "exactly one of"),
        (CPB_LINE, '"0000016732": {note: n}', "exactly one of"),
        (CPB_LINE, '"0000016732": {kind: brand}', "has no note"),
        (CPB_LINE, f"{CPB_LINE}\n  1234567890: {{kind: brand, note: n}}", "quoted 10-digit CIK"),
        ("{reason_code: not_reviewed, note: n}", "{kind: brand, note: n}", "may not default a kind"),
        ("note: n\nfilers", "note: n\nextra: 1\nfilers", "top-level keys"),
    ],
)
def test_the_loader_rejects(old, new, message) -> None:
    assert VALID.count(old) == 1
    with pytest.raises(ValueError, match=message):
        parse_segment_kinds(VALID.replace(old, new), AXES)


def test_the_spec_says_a_shared_kind_is_not_a_licence_to_compare() -> None:
    assert "Two filers with the same kind are still not comparable" in SEGMENT_KINDS.note


@pytest.mark.parametrize("text", [
    VALID + "\nkind_version: other\n",
    VALID.replace(CPB_LINE, CPB_LINE + "\n  '0000016732': {kind: brand, note: n}"),
    VALID.replace(CPB_LINE, CPB_LINE + '\n  "00000167\\u00332": {kind: brand, note: n}'),
    VALID.replace(CPB_LINE, '"0000016732": {kind: product_category, "k\\u0069nd": brand, note: n}'),
    VALID.replace(CPB_LINE, '"0000016732": {&field kind: product_category, *field : brand, note: n}'),
    VALID.replace("undeclared: {reason_code: not_reviewed, note: n}",
                  "undeclared: {reason_code: not_reviewed, note: n, note: overridden}"),
])
def test_duplicates_are_rejected_after_yaml_decoding_at_every_mapping_depth(text) -> None:
    with pytest.raises(ValueError, match="declared twice"):
        parse_segment_kinds(text, AXES)


@pytest.mark.parametrize("filers", [
    '  "0000016732": {<<: {kind: product_category, note: n}, kind: brand}',
    '  "0000016732": {<<: [{kind: product_category, note: n}, {kind: brand}]}',
    '  <<: [{"0000016732": {kind: product_category, note: n}},'
    ' {"0000016732": {kind: brand, note: n}}]',
])
def test_yaml_merges_cannot_silently_override_an_answer(filers) -> None:
    # Merge keys are currently unsupported; either a YAML rejection or an
    # explicit duplicate rejection is safe. Accepting the override is not.
    text = VALID.replace("  " + CPB_LINE, filers)
    with pytest.raises((ValueError, yaml.YAMLError)):
        parse_segment_kinds(text, AXES)


# --- what is stored (AC 2, 3, 5) ---------------------------------------------


@requires_db
async def test_every_universe_filer_gets_its_one_expected_row(db_session) -> None:
    assert {e.ticker for e in PHASE1_UNIVERSE} == set(EXPECTED)
    for entry in PHASE1_UNIVERSE:
        await _issuer(db_session, entry.cik, entry.ticker)
        await materialize_segment_kind(db_session, entry.cik)
    rows = await _kinds(db_session)
    assert len(rows) == 13
    tickers = dict((await db_session.execute(select(Issuer.cik, Issuer.ticker))).all())
    assert {tickers[r.issuer_cik]: (r.status, r.kind, r.reason_code) for r in rows} == EXPECTED
    assert {r.kind_version for r in rows} == {VERSION}
    notes = {tickers[r.issuer_cik]: r.note for r in rows}
    assert "International and Restaurant Holdings" in notes["QSR"]  # D-o
    assert "otex:ReportableSegmentMember" in notes["OTEX"]
    for ticker in ("SHOP", "CP", "OTEX"):  # one filing each was surveyed, not a history
        assert "latest 10-K surveyed on 2026-09-08" in notes[ticker]
    assert "does not say the filer reports no segments" in notes["AAPL"]


@requires_db
async def test_a_second_run_refreshes_one_row_and_leaves_other_versions_alone(db_session) -> None:
    await _issuer(db_session, CPB, "CPB")
    await materialize_segment_kind(db_session, CPB)
    # Every non-key column made stale, so each one's refresh is checked.
    old = datetime(2000, 1, 1, tzinfo=timezone.utc)
    stale = dict(status="insufficient_data", kind=None, reason_code="not_reviewed",
                 note="stale", computed_at=old)
    await db_session.execute(update(IssuerSegmentKind).values(**stale))
    await db_session.execute(insert(IssuerSegmentKind).values(
        issuer_cik=CPB, kind_version="segment_kinds_v0", **stale,
    ))
    assert await materialize_segment_kind(db_session, CPB) == "product_category"
    db_session.expire_all()
    rows = await _kinds(db_session)
    assert len(rows) == 2
    history, current = rows
    assert (history.kind_version, history.status, history.note, history.computed_at) == (
        "segment_kinds_v0", "insufficient_data", "stale", old,
    )
    assert (current.kind_version, current.status, current.kind, current.reason_code) == (
        VERSION, "ok", "product_category", None,
    )
    assert current.note.startswith("Meals & Beverages and Snacks")
    assert current.computed_at > old


@requires_db
async def test_run_issuer_commits_the_kind_for_a_filer_with_no_payloads(db_session) -> None:
    from pipeline import run

    fixtures = Path(__file__).parent / "fixtures"
    payload = json.loads((fixtures / "shop_company_facts.json").read_text())
    summary = await run.run_issuer(db_session, payload, ticker="SHOP")
    assert summary["segments"] == {"written": 0, "removed": 0, "insufficient": 0}
    async with AsyncSession(bind=db_session.bind) as committed:
        rows = await _kinds(committed)
        assert len(rows) == 1
        assert (rows[0].issuer_cik, rows[0].reason_code) == (summary["cik"], "no_segment_axis")
    assert summary["segment_kind"] == "no_segment_axis"


def _cpb_pipeline_inputs() -> tuple[dict, dict]:
    from ingestion.inline_xbrl import parse_instance

    fixtures = Path(__file__).parent / "fixtures"
    accession = "0000016732-25-000112"
    return json.loads((fixtures / "cpb_company_facts.json").read_text()), {
        "ticker": "CPB",
        "inline_facts": parse_instance(
            (fixtures / "cpb_instance.xml").read_text(), accession_number=accession, fiscal_year=2025,
        ),
        "inline_accession_number": accession,
    }


@requires_db
async def test_run_issuer_commits_a_kind_beside_its_filed_payloads(db_session) -> None:
    from pipeline import run

    payload, kwargs = _cpb_pipeline_inputs()
    summary = await run.run_issuer(db_session, payload, **kwargs)
    assert summary["segments"] == {"written": 18, "removed": 0, "insufficient": 0}
    async with AsyncSession(bind=db_session.bind) as committed:
        payloads = (await committed.execute(select(SegmentPayload))).scalars().all()
        assert len(payloads) == 18
        assert {p.issuer_cik for p in payloads} == {CPB}
        kinds = await _kinds(committed)
        assert len(kinds) == 1
        assert (kinds[0].issuer_cik, kinds[0].kind_version, kinds[0].status,
                kinds[0].kind, kinds[0].reason_code) == (
            CPB, "segment_kinds_v1", "ok", "product_category", None,
        )
    assert summary["segment_kind"] == "product_category"


@requires_db
async def test_a_kind_write_failure_rolls_back_its_filed_payloads(db_session, monkeypatch) -> None:
    from pipeline import run

    called = []

    async def fail_kind_write(session, cik):
        pending = (await session.execute(select(SegmentPayload))).scalars().all()
        assert len(pending) == 18
        assert {p.issuer_cik for p in pending} == {CPB}
        called.append(cik)
        raise RuntimeError("injected kind write failure")

    monkeypatch.setattr(run, "materialize_segment_kind", fail_kind_write)
    payload, kwargs = _cpb_pipeline_inputs()
    with pytest.raises(RuntimeError, match="injected kind write failure"):
        await run.run_issuer(db_session, payload, **kwargs)
    assert called == [CPB]
    await db_session.rollback()
    async with AsyncSession(bind=db_session.bind) as committed:
        assert (await committed.execute(select(SegmentPayload))).scalars().all() == []
        assert await _kinds(committed) == []
        assert (await committed.execute(select(Issuer))).scalars().all() == []


@requires_db
async def test_make_segments_writes_a_kind_for_every_stored_issuer(db_session, monkeypatch) -> None:
    from contextlib import asynccontextmanager

    from segments import __main__ as cli

    for cik, ticker in ((CPB, "CPB"), (OTEX, "OTEX"), ("0000320187", "NKE")):
        await _issuer(db_session, cik, ticker)
    await db_session.flush()

    @asynccontextmanager
    async def session():
        yield db_session

    monkeypatch.setattr(cli, "get_sessionmaker", lambda: session)
    await cli.main()
    rows = await _kinds(db_session)
    assert len(rows) == 3
    assert {r.issuer_cik: r.kind or r.reason_code for r in rows} == {
        CPB: "product_category", OTEX: "single_generic_member", "0000320187": "not_reviewed",
    }


# --- the table's own guarantees (AC 1) ---------------------------------------


async def _recreate_with_migration(db_session) -> None:
    migration = _load("d7a2f5b8c316_add_issuer_segment_kinds.py", "c4e8b1d93f27")
    connection = await db_session.connection()

    def roundtrip(sync_connection):
        migration.op = Operations(MigrationContext.configure(sync_connection))
        migration.downgrade()
        assert "issuer_segment_kinds" not in inspect(sync_connection).get_table_names()
        migration.upgrade()
        inspector = inspect(sync_connection)
        dialect = sync_connection.dialect
        assert {
            c["name"]: (str(c["type"].compile(dialect=dialect)), c["nullable"])
            for c in inspector.get_columns("issuer_segment_kinds")
        } == {
            c.name: (str(c.type.compile(dialect=dialect)), c.nullable)
            for c in IssuerSegmentKind.__table__.columns
        }
        assert [
            (fk["constrained_columns"], fk["referred_table"], fk["referred_columns"])
            for fk in inspector.get_foreign_keys("issuer_segment_kinds")
        ] == [(["issuer_cik"], "issuers", ["cik"])]
        assert {
            u["name"]: u["column_names"]
            for u in inspector.get_unique_constraints("issuer_segment_kinds")
        } == {"uq_issuer_segment_kinds_key": ["issuer_cik", "kind_version"]}

    await connection.run_sync(roundtrip)


@requires_db
@pytest.mark.parametrize("schema", ["model", "alembic"])
async def test_the_table_refuses_a_kind_with_a_reason_or_neither(db_session, schema) -> None:
    if schema == "alembic":
        await _recreate_with_migration(db_session)
    await _issuer(db_session, CPB, "CPB")
    await _issuer(db_session, QSR, "QSR")
    await db_session.flush()
    base = dict(issuer_cik=CPB, kind_version=VERSION, note="n")
    for status, kind, reason_code in (
        ("ok", None, None),
        ("ok", "brand", "not_reviewed"),
        ("insufficient_data", None, None),
        ("insufficient_data", "brand", "not_reviewed"),
        ("unknown", "brand", None),
        ("unknown", None, "not_reviewed"),
    ):
        with pytest.raises(IntegrityError, match="ck_issuer_segment_kinds_status"):
            async with db_session.begin_nested():
                await db_session.execute(insert(IssuerSegmentKind).values(
                    **base, status=status, kind=kind, reason_code=reason_code,
                ))
    await db_session.execute(insert(IssuerSegmentKind).values(**base, status="ok", kind="brand"))
    with pytest.raises(IntegrityError, match="uq_issuer_segment_kinds_key"):
        async with db_session.begin_nested():
            await db_session.execute(insert(IssuerSegmentKind).values(
                **base, status="ok", kind="geography",
            ))
    # Each key column is part of the key: changing either one is a new row.
    for change in ({"issuer_cik": QSR}, {"kind_version": "segment_kinds_v0"}):
        await db_session.execute(insert(IssuerSegmentKind).values(
            **{**base, **change}, status="ok", kind="brand",
        ))
    assert len(await _kinds(db_session)) == 3
