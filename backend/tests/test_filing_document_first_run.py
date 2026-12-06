"""First ingestion must populate documents, not only a second ingestion."""
import json
from pathlib import Path
from sqlalchemy import select
from app.models import Filing
from ingestion.submissions import FilingDocument
from pipeline.run import run_issuer
from tests.conftest import requires_db


@requires_db
async def test_first_ingestion_stores_both_literal_filing_documents(db_session):
    payload = json.loads((Path(__file__).parent / "fixtures/shop_company_facts.json").read_text())
    assert (await db_session.execute(select(Filing))).scalars().all() == []
    summary = await run_issuer(db_session, payload, ticker="SHOP", filing_documents={
        "0001594805-24-000010": FilingDocument("shop-2023.htm", False),
        "0001594805-25-000010": FilingDocument("shop-2024.htm", True),
    })
    assert summary["documents"] == {"updated": 2, "unchanged": 0, "not_in_submissions": 0}
    rows = (await db_session.execute(select(Filing))).scalars().all()
    assert len(rows) == 2
    assert {f.accession_number: (f.primary_document, f.is_inline_xbrl) for f in rows} == {
        "0001594805-24-000010": ("shop-2023.htm", False),
        "0001594805-25-000010": ("shop-2024.htm", True),
    }
