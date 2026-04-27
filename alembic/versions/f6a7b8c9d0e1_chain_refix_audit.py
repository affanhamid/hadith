"""chain_refixes audit table

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-04-27 00:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision: str = "f6a7b8c9d0e1"
down_revision: Union[str, None] = "e5f6a7b8c9d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "chain_refixes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("hadith_id", sa.Integer(), nullable=False),
        sa.Column("refixed_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("old_chain", JSONB(), nullable=False),
        sa.Column("new_chain", JSONB(), nullable=False),
    )
    op.create_index("ix_chain_refixes_hadith", "chain_refixes", ["hadith_id"])


def downgrade() -> None:
    op.drop_index("ix_chain_refixes_hadith", table_name="chain_refixes")
    op.drop_table("chain_refixes")
