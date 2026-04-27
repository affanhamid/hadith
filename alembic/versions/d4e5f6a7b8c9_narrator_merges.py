"""narrator_merges audit table

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-04-24 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "narrator_merges",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("canonical_id", sa.Integer(), nullable=False),
        sa.Column("merged_id", sa.Integer(), nullable=False),
        sa.Column("merged_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("similarity_score", sa.Float()),
        sa.Column("merged_data", JSONB()),
    )
    op.create_index("ix_narrator_merges_canonical", "narrator_merges", ["canonical_id"])
    op.create_index("ix_narrator_merges_merged", "narrator_merges", ["merged_id"])


def downgrade() -> None:
    op.drop_index("ix_narrator_merges_merged", table_name="narrator_merges")
    op.drop_index("ix_narrator_merges_canonical", table_name="narrator_merges")
    op.drop_table("narrator_merges")
