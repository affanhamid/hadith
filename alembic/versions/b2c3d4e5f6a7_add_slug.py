"""add slug column to hadiths

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-04-23 00:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("hadiths", sa.Column("slug", sa.Text(), nullable=True))
    op.create_index("ix_hadiths_slug", "hadiths", ["slug"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_hadiths_slug", table_name="hadiths")
    op.drop_column("hadiths", "slug")
