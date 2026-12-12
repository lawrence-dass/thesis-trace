"""concept mappings unique key includes axis

Ops 38. concepts_v23 maps us-gaap:CommonStockSharesOutstanding to
shares_outstanding twice: plain (axis NULL) and on the statement of equity's
CommonStockMember (axis us-gaap:StatementEquityComponentsAxis), the one exception
to AD-3 rule 0. The old key (version, concept, taxonomy, tag) could hold only one
of them, so `seed_concept_mappings` would have raised a unique violation in the
nightly pipeline. The axis joins the key; NULLS NOT DISTINCT keeps two plain rows
for one tag a violation, exactly as before.

Additive: every row the old key admitted is still unique under the new one, so the
code already deployed keeps working when this runs first (`make prod-migrate`).

Revision ID: f71b60d4393a
Revises: e5b9a3c7d214
Create Date: 2026-12-11 09:02:15.803180
"""
from typing import Sequence, Union

from alembic import op


revision: str = 'f71b60d4393a'
down_revision: Union[str, None] = 'e5b9a3c7d214'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD = ["mapping_version", "canonical_concept", "source_taxonomy", "source_concept"]


def upgrade() -> None:
    op.drop_constraint("uq_concept_mappings_version_key", "concept_mappings", type_="unique")
    op.create_unique_constraint(
        "uq_concept_mappings_version_key",
        "concept_mappings",
        [*_OLD, "axis"],
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    # Fails if a version holds the same tag under two axes (concepts_v23 does):
    # those rows cannot satisfy the narrower key, and dropping one would rewrite
    # the audit projection. Delete that version's rows deliberately first.
    op.drop_constraint("uq_concept_mappings_version_key", "concept_mappings", type_="unique")
    op.create_unique_constraint("uq_concept_mappings_version_key", "concept_mappings", _OLD)
