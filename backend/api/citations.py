"""The citation map behind the citation card (Ops 18b, #207).

One map per company page, fetched server-side: every CURRENT canonical fact with its
filed tag and its filing's document, plus the operands of every derivation rule a page
can show. Read-only (AD-1) and computed on request from materialized rows.
"""

from __future__ import annotations

from sqlalchemy import and_, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.repository import get_issuer_by_ticker
from api.schemas import CitationFactOut, CitationFilingOut, CitationMapOut, CitationRuleOut
from app.models import CanonicalFact, Filing, RawFact
from canonicalization.mappings.engine import DERIVATION_RULES, MAPPING_VERSION
from fundamentals.engine import FUNDAMENTALS_RULE_OPERANDS


def citation_rules() -> dict[str, CitationRuleOut]:
    """Operation and operands per rule, from the declarations themselves (never retyped
    here). Every fundamentals_v1 rule is a subtraction (FUNDAMENTALS_RULE_OPERANDS)."""
    rules = {
        rule.rule: CitationRuleOut(operation=rule.operation, operands=list(rule.operands))
        for rule in DERIVATION_RULES
    }
    rules.update({
        name: CitationRuleOut(operation="subtract", operands=list(operands))
        for name, operands in FUNDAMENTALS_RULE_OPERANDS.items()
    })
    return rules


async def _restated_keys(session: AsyncSession, cik: str) -> set[tuple[str, str, int]]:
    """(accession, concept, year) keys whose stored value or filed tag ever differed.

    Every row counts: any mapping version, superseded or not, because a chip can cite
    a run scored on any of them. A derived row has no raw fact, so its NULL tag is not
    a second tag (count(DISTINCT) ignores NULL).
    """
    tag = RawFact.taxonomy + literal(":") + RawFact.concept
    rows = await session.execute(
        select(CanonicalFact.accession_number, CanonicalFact.canonical_concept, CanonicalFact.fiscal_year)
        .outerjoin(RawFact, RawFact.id == CanonicalFact.selected_from_raw_fact_id)
        .where(CanonicalFact.issuer_cik == cik)
        .group_by(CanonicalFact.accession_number, CanonicalFact.canonical_concept, CanonicalFact.fiscal_year)
        .having(
            (func.count(func.distinct(CanonicalFact.value)) > 1)
            | (func.count(func.distinct(tag)) > 1)
        )
    )
    return {(r.accession_number, r.canonical_concept, r.fiscal_year) for r in rows}


async def get_citation_map(session: AsyncSession, ticker: str) -> CitationMapOut | None:
    issuer = await get_issuer_by_ticker(session, ticker)
    if issuer is None:
        return None

    restated = await _restated_keys(session, issuer.cik)
    rows = await session.execute(
        select(CanonicalFact, Filing, RawFact.taxonomy, RawFact.concept)
        .join(Filing, Filing.accession_number == CanonicalFact.accession_number)
        .outerjoin(RawFact, RawFact.id == CanonicalFact.selected_from_raw_fact_id)
        .where(
            and_(
                CanonicalFact.issuer_cik == issuer.cik,
                CanonicalFact.mapping_version == MAPPING_VERSION,
                CanonicalFact.superseded.is_(False),
            )
        )
        .order_by(CanonicalFact.canonical_concept, CanonicalFact.fiscal_year)
    )

    facts = []
    filings: dict[str, CitationFilingOut] = {}
    for fact, filing, taxonomy, concept in rows:
        facts.append(
            CitationFactOut(
                canonical_concept=fact.canonical_concept,
                fiscal_year=fact.fiscal_year,
                accession_number=fact.accession_number,
                value=format(fact.value, "f"),
                unit=fact.unit or None,
                derivation=fact.derivation,
                source_tag=f"{taxonomy}:{concept}" if taxonomy and concept else None,
                restated=(fact.accession_number, fact.canonical_concept, fact.fiscal_year) in restated,
            )
        )
        if filing.accession_number not in filings:
            filings[filing.accession_number] = CitationFilingOut(
                form_type=filing.form_type,
                filing_date=filing.filing_date.isoformat(),
                fiscal_year=filing.fiscal_year,
                fiscal_year_end=filing.fiscal_year_end.isoformat(),
                primary_document=filing.primary_document or None,
                is_inline_xbrl=filing.is_inline_xbrl,
            )

    return CitationMapOut(
        ticker=issuer.ticker,
        cik=issuer.cik,
        mapping_version=MAPPING_VERSION,
        facts=facts,
        filings=filings,
        rules=citation_rules(),
    )
