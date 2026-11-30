"""add reverse dcf comparison figures

Ops 9 / reverse_dcf_v2: the 5-year multiples and the recent-window revenue CAGR the
price card shows beside the implied rate. Stored rather than computed on read (AD-1).
All nullable: a v1 row has none of them, and each is NULL exactly when its rate is.

Revision ID: 9c993b00d588
Revises: a9d3e7f25c18
Create Date: 2026-11-29 18:17:48.391214
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '9c993b00d588'
down_revision: Union[str, None] = 'a9d3e7f25c18'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: NUMERIC(18,10), the existing rate scale. The largest possible multiple is 2^5 = 32
#: (the solver's +100% upper bound), well inside the 8 integer digits it allows.
_RATE_COLUMNS = (
    "implied_multiple",
    "range_low_multiple",
    "range_high_multiple",
    "historical_multiple",
    "recent_revenue_cagr",
    "recent_multiple",
)
_YEAR_COLUMNS = ("recent_from_fiscal_year", "recent_to_fiscal_year")


def upgrade() -> None:
    for name in _RATE_COLUMNS:
        op.add_column("reverse_dcf_runs", sa.Column(name, sa.Numeric(18, 10), nullable=True))
    for name in _YEAR_COLUMNS:
        op.add_column("reverse_dcf_runs", sa.Column(name, sa.Integer(), nullable=True))


def downgrade() -> None:
    for name in reversed(_YEAR_COLUMNS):
        op.drop_column("reverse_dcf_runs", name)
    for name in reversed(_RATE_COLUMNS):
        op.drop_column("reverse_dcf_runs", name)
