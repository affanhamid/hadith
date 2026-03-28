from datetime import datetime

from sqlalchemy import ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Narrator(Base):
    __tablename__ = "narrators"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name_ar: Mapped[str] = mapped_column(Text, nullable=False)
    full_name_en: Mapped[str | None] = mapped_column(Text)
    kunyah: Mapped[str | None] = mapped_column(Text)
    laqab: Mapped[str | None] = mapped_column(Text)
    nisbah: Mapped[str | None] = mapped_column(Text)
    birth_year_ah: Mapped[int | None]
    death_year_ah: Mapped[int | None]
    birth_place: Mapped[str | None] = mapped_column(Text)
    death_place: Mapped[str | None] = mapped_column(Text)
    tabaqah: Mapped[int | None]
    gender: Mapped[str] = mapped_column(Text, default="male")
    bio_summary_ar: Mapped[str | None] = mapped_column(Text)
    entry_type: Mapped[str] = mapped_column(Text, default="main")
    raw_text: Mapped[str | None] = mapped_column(Text)
    gemini_response: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class NarratorAlias(Base):
    __tablename__ = "narrator_aliases"

    id: Mapped[int] = mapped_column(primary_key=True)
    narrator_id: Mapped[int] = mapped_column(ForeignKey("narrators.id"))
    alias_ar: Mapped[str] = mapped_column(Text, nullable=False)


class NarratorTeacher(Base):
    __tablename__ = "narrator_teachers"

    id: Mapped[int] = mapped_column(primary_key=True)
    narrator_id: Mapped[int] = mapped_column(ForeignKey("narrators.id"))
    teacher_name_ar: Mapped[str] = mapped_column(Text, nullable=False)
    teacher_narrator_id: Mapped[int | None] = mapped_column(ForeignKey("narrators.id"))


class NarratorStudent(Base):
    __tablename__ = "narrator_students"

    id: Mapped[int] = mapped_column(primary_key=True)
    narrator_id: Mapped[int] = mapped_column(ForeignKey("narrators.id"))
    student_name_ar: Mapped[str] = mapped_column(Text, nullable=False)
    student_narrator_id: Mapped[int | None] = mapped_column(ForeignKey("narrators.id"))


class JarhTadil(Base):
    __tablename__ = "jarh_tadil"

    id: Mapped[int] = mapped_column(primary_key=True)
    narrator_id: Mapped[int] = mapped_column(ForeignKey("narrators.id"))
    scholar_name_ar: Mapped[str] = mapped_column(Text, nullable=False)
    evaluation_ar: Mapped[str] = mapped_column(Text, nullable=False)
    evaluation_type: Mapped[str] = mapped_column(Text)
