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
    reliability_score: Mapped[float | None] = mapped_column()  # 0-1 aggregate from jarh/tadil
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


class Book(Base):
    __tablename__ = "books"

    id: Mapped[int] = mapped_column(primary_key=True)
    title_ar: Mapped[str] = mapped_column(Text, nullable=False)
    title_en: Mapped[str | None] = mapped_column(Text)
    author_name_ar: Mapped[str | None] = mapped_column(Text)


class Hadith(Base):
    __tablename__ = "hadiths"

    id: Mapped[int] = mapped_column(primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"))
    hadith_no: Mapped[str | None] = mapped_column(Text)
    chapter_ar: Mapped[str | None] = mapped_column(Text)
    text_ar: Mapped[str] = mapped_column(Text, nullable=False)
    text_en: Mapped[str | None] = mapped_column(Text)
    sanadset_id: Mapped[int | None]  # original ID from Sanadset
    external_ref: Mapped[str | None] = mapped_column(Text)  # e.g. sunnah.com URN
    hadith_type: Mapped[str | None] = mapped_column(Text)  # marfu | mawquf | maqtu | mursal | balagh | fatwa
    slug: Mapped[str | None] = mapped_column(Text)  # e.g. Bu.1.1, Ma.4.2 — unique identifier


class ChainNarrator(Base):
    __tablename__ = "chain_narrators"

    id: Mapped[int] = mapped_column(primary_key=True)
    hadith_id: Mapped[int] = mapped_column(ForeignKey("hadiths.id"))
    narrator_id: Mapped[int | None] = mapped_column(ForeignKey("narrators.id"))
    position: Mapped[int] = mapped_column()  # order in chain (0 = closest to Prophet)
    raw_name: Mapped[str | None] = mapped_column(Text)  # original name from Sanadset
    similarity_score: Mapped[float | None]  # trigram match confidence


class JarhTadil(Base):
    __tablename__ = "jarh_tadil"

    id: Mapped[int] = mapped_column(primary_key=True)
    narrator_id: Mapped[int] = mapped_column(ForeignKey("narrators.id"))
    scholar_name_ar: Mapped[str] = mapped_column(Text, nullable=False)
    evaluation_ar: Mapped[str] = mapped_column(Text, nullable=False)
    evaluation_type: Mapped[str] = mapped_column(Text)
