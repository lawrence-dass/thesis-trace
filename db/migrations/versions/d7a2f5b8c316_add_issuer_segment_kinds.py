"""issuer_segment_kinds — what each filer's "segment" means (Story 13.5c)

One row per issuer per kind_version, written from segment_kinds_v1.yaml by the
pipeline. Fully recomputable, so the downgrade simply drops it.

Revision ID: d7a2f5b8c316
Revises: c4e8b1d93f27
Create Date: 2026-12-03
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d7a2f5b8c316"
down_revision: Union[str, None] = "c4e8b1d93f27"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "issuer_segment_kinds",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("issuer_cik", sa.String(length=10), nullable=False),
        sa.Column("kind_version", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=True),
        sa.Column("reason_code", sa.String(length=32), nullable=True),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column(
            "computed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["issuer_cik"], ["issuers.cik"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("issuer_cik", "kind_version", name="uq_issuer_segment_kinds_key"),
        # A kind or an explained absence (AD-16), never both and never neither.
        sa.CheckConstraint(
            "(status = 'ok' AND kind IS NOT NULL AND reason_code IS NULL) OR "
            "(status = 'insufficient_data' AND kind IS NULL AND reason_code IS NOT NULL)",
            name="ck_issuer_segment_kinds_status",
        ),
    )


def downgrade() -> None:
    op.drop_table("issuer_segment_kinds")
