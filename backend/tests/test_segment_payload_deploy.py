"""Schema-first deployment and transaction boundaries; all inputs are local fixtures."""

import json
from pathlib import Path

import pytest
import yaml
from sqlalchemy import func, select
from sqlalchemy.exc import ProgrammingError

from app.models import CanonicalFact, Issuer, RawFact, ScoreRun, SegmentPayload
from pipeline.run import run_issuer
from tests.conftest import requires_db
from tests.test_brand_figures import QSR, _issuer

ROOT = Path(__file__).resolve().parents[2]


def test_nightly_migrates_before_the_pipeline_and_cannot_ignore_migration_failure() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/pipeline.yml").read_text())
    steps = workflow["jobs"]["pipeline"]["steps"]
    migrations = [(i, s) for i, s in enumerate(steps)
                  if s.get("run") == "uv run --project backend alembic upgrade head"]
    pipeline = [(i, s) for i, s in enumerate(steps)
                if s.get("run") == "uv run python -m pipeline.run"]
    assert len(migrations) == len(pipeline) == 1
    assert migrations[0][0] < pipeline[0][0]
    assert not migrations[0][1].get("continue-on-error", False)
    assert "if" not in migrations[0][1]
    assert "if" not in pipeline[0][1]  # default success gate, never always()


@requires_db
async def test_missing_segment_table_rolls_back_the_issuer_but_keeps_prior_work(db_session) -> None:
    await _issuer(db_session, QSR, "QSR")
    connection = await db_session.connection()
    await connection.run_sync(SegmentPayload.__table__.drop)
    await db_session.commit()
    payload = json.loads((ROOT / "backend/tests/fixtures/shop_company_facts.json").read_text())
    with pytest.raises(ProgrammingError, match="segment_payloads"):
        await run_issuer(db_session, payload, ticker="SHOP")
    await db_session.rollback()
    issuers = (await db_session.execute(select(Issuer.cik))).scalars().all()
    assert issuers == [QSR]
    for table in (RawFact, CanonicalFact, ScoreRun):
        assert (await db_session.execute(select(func.count()).select_from(table))).scalar_one() == 0
