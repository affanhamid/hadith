"""drop old jarh_tadil type check, add narrators.reliability_score

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-04-23 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Old CHECK allowed only jarh/tadil/mixed; drop so we can use 10 ranks
    op.execute("ALTER TABLE jarh_tadil DROP CONSTRAINT IF EXISTS jarh_tadil_evaluation_type_check")
    op.add_column("narrators", sa.Column("reliability_score", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("narrators", "reliability_score")
    op.execute(
        "ALTER TABLE jarh_tadil ADD CONSTRAINT jarh_tadil_evaluation_type_check "
        "CHECK (evaluation_type IN ('jarh', 'tadil', 'mixed'))"
    )
