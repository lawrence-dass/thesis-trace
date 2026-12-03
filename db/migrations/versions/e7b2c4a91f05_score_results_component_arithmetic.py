"""score_results: each component's input and contribution

Ops 13: Altman computed each ratio and kept only ratio x weight; Beneish kept each
index and never its weighted term. Both are now stored at write time, so the company
page can show input x weight = contribution without dividing or multiplying on read
(AD-1). Nullable: condition models and uncomputable components carry neither, and runs
written before this revision have neither until `make rescore` (or the nightly pipeline)
supersedes them.

Revision ID: e7b2c4a91f05
Revises: 9c993b00d588
Create Date: 2026-12-01 12:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e7b2c4a91f05"
down_revision: Union[str, None] = "9c993b00d588"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = ("input_value", "contribution")


def upgrade() -> None:
    for name in _COLUMNS:
        op.add_column("score_results", sa.Column(name, sa.Numeric(28, 6), nullable=True))


def downgrade() -> None:
    for name in reversed(_COLUMNS):
        op.drop_column("score_results", name)
