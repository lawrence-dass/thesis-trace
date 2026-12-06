"""filings.primary_document + is_inline_xbrl — each filing's main document (Ops 18a)

Both read from EDGAR's submissions JSON (`primaryDocument`, `isInlineXBRL`). Nullable:
null means "not yet known", never "none". Filing metadata is a mutable projection
(raw_store/repository.py), so the downgrade simply drops them.

Revision ID: e5b9a3c7d214
Revises: d7a2f5b8c316
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e5b9a3c7d214"
down_revision: Union[str, None] = "d7a2f5b8c316"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("filings", sa.Column("primary_document", sa.String(length=256), nullable=True))
    op.add_column("filings", sa.Column("is_inline_xbrl", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("filings", "is_inline_xbrl")
    op.drop_column("filings", "primary_document")
