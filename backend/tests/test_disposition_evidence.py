"""AC 7 evidence must identify relevant candidates, not coincidental values."""
from datetime import date
from sqlalchemy import select
from app.models import RawFact
from tests.conftest import requires_db
from tests.test_disposition_data_quality import mod, _issuer, _issue, _raw


@requires_db
async def test_evidence_cannot_borrow_an_unrelated_concepts_value(db_session, capsys) -> None:
    ko = await _issuer(db_session, "0000021344", "KO")
    await _issue(db_session, ko, "revenue", 2017, ["35410000000", "36212000000"])
    await _raw(db_session, ko, 35410000000, None)
    await _raw(db_session, ko, 36212000000, None)
    facts = (await db_session.execute(select(RawFact))).scalars().all()
    assert len(facts) == 2
    for fact in facts:
        fact.concept = "Assets"
    await db_session.flush()
    assert await mod.evidence(db_session, date(2000, 1, 1)) == 1
    assert "FAIL KO FY2017 revenue" in capsys.readouterr().out


@requires_db
async def test_evidence_cannot_borrow_quarterly_values(db_session) -> None:
    ko = await _issuer(db_session, "0000021344", "KO")
    await _issue(db_session, ko, "revenue", 2017, ["35410000000", "36212000000"])
    await _raw(db_session, ko, 35410000000, None)
    await _raw(db_session, ko, 36212000000, None)
    facts = (await db_session.execute(select(RawFact))).scalars().all()
    assert len(facts) == 2
    for fact in facts:
        fact.period_start = date(2017, 10, 1)
    await db_session.flush()
    assert await mod.evidence(db_session, date(2000, 1, 1)) == 1


@requires_db
async def test_evidence_with_empty_values_is_not_a_verdict(db_session, capsys) -> None:
    ko = await _issuer(db_session, "0000021344", "KO")
    await _issue(db_session, ko, "revenue", 2017, [])
    assert await mod.evidence(db_session, date(2000, 1, 1)) == 1
    assert "FAIL KO FY2017 revenue" in capsys.readouterr().out
