"""add hadith_type and external_ref

Revision ID: a1b2c3d4e5f6
Revises: 039879ce64fd
Create Date: 2026-04-23 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "039879ce64fd"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("hadiths", sa.Column("external_ref", sa.Text(), nullable=True))
    op.add_column("hadiths", sa.Column("hadith_type", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_hadiths_hadith_type",
        "hadiths",
        "hadith_type IS NULL OR hadith_type IN ('marfu', 'mawquf', 'maqtu', 'mursal', 'balagh', 'fatwa')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_hadiths_hadith_type", "hadiths", type_="check")
    op.drop_column("hadiths", "hadith_type")
    op.drop_column("hadiths", "external_ref")
