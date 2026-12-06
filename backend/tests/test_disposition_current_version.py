"""Obsolete and superseded canonical facts never justify hiding a warning."""
import pytest
from sqlalchemy import select
from app.models import CanonicalFact
from tests.conftest import requires_db
from tests.test_disposition_data_quality import _world, _refuses


@requires_db
@pytest.mark.parametrize("obsolete", ["version", "superseded"])
@pytest.mark.parametrize("concept,reason", [("shares_outstanding", "gives None"), ("receivables", "only explanation")])
async def test_only_live_current_version_facts_support_closing_a_warning(db_session, tmp_path, obsolete, concept, reason):
    _rows, spec = await _world(db_session)
    facts = (await db_session.execute(select(CanonicalFact).where(CanonicalFact.canonical_concept == concept))).scalars().all()
    assert len(facts) == 1
    if obsolete == "version":
        facts[0].mapping_version = "concepts_prior_review_fixture"
    else:
        facts[0].superseded = True
    await db_session.flush()
    await _refuses(db_session, tmp_path, spec, reason)
