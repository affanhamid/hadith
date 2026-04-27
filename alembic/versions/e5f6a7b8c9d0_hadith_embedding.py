"""hadith embedding column + HNSW index

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-04-27 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e5f6a7b8c9d0"
down_revision: Union[str, None] = "d4e5f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # vector(768) — Gemini embeddings reduced to 768 dims for storage efficiency
    op.execute("ALTER TABLE hadiths ADD COLUMN embedding vector(768)")
    # HNSW for fast cosine similarity search
    op.execute(
        "CREATE INDEX ix_hadiths_embedding ON hadiths USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_hadiths_embedding")
    op.execute("ALTER TABLE hadiths DROP COLUMN embedding")
