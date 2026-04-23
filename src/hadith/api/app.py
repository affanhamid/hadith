from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, or_, select, text

from hadith.db.models import (
    Book, ChainNarrator, Hadith, JarhTadil, Narrator, NarratorAlias, NarratorStudent, NarratorTeacher,
)
from hadith.db.session import async_session

app = FastAPI(title="Hadith API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/narrators")
async def list_narrators(
    q: str = "",
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    entry_type: str = "",
    tabaqah: int | None = None,
):
    async with async_session() as session:
        query = select(Narrator)
        count_query = select(func.count(Narrator.id))

        if q:
            like = f"%{q}%"
            filter_cond = (
                Narrator.full_name_ar.ilike(like)
                | Narrator.kunyah.ilike(like)
                | Narrator.nisbah.ilike(like)
                | Narrator.laqab.ilike(like)
            )
            query = query.where(filter_cond)
            count_query = count_query.where(filter_cond)

        if entry_type:
            query = query.where(Narrator.entry_type == entry_type)
            count_query = count_query.where(Narrator.entry_type == entry_type)

        if tabaqah is not None:
            query = query.where(Narrator.tabaqah == tabaqah)
            count_query = count_query.where(Narrator.tabaqah == tabaqah)

        total = (await session.execute(count_query)).scalar()
        query = query.order_by(Narrator.id).offset((page - 1) * per_page).limit(per_page)
        result = await session.execute(query)
        narrators = result.scalars().all()

        return {
            "total": total,
            "page": page,
            "per_page": per_page,
            "pages": (total + per_page - 1) // per_page,
            "data": [
                {
                    "id": n.id,
                    "full_name_ar": n.full_name_ar,
                    "kunyah": n.kunyah,
                    "laqab": n.laqab,
                    "nisbah": n.nisbah,
                    "birth_year_ah": n.birth_year_ah,
                    "death_year_ah": n.death_year_ah,
                    "tabaqah": n.tabaqah,
                    "gender": n.gender,
                    "entry_type": n.entry_type,
                    "reliability_score": n.reliability_score,
                }
                for n in narrators
            ],
        }


@app.get("/api/narrators/{narrator_id}")
async def get_narrator(narrator_id: int):
    async with async_session() as session:
        narrator = (await session.execute(select(Narrator).where(Narrator.id == narrator_id))).scalar_one_or_none()
        if not narrator:
            return {"error": "not found"}, 404

        teachers = (await session.execute(
            select(NarratorTeacher).where(NarratorTeacher.narrator_id == narrator_id)
        )).scalars().all()

        students = (await session.execute(
            select(NarratorStudent).where(NarratorStudent.narrator_id == narrator_id)
        )).scalars().all()

        aliases = (await session.execute(
            select(NarratorAlias).where(NarratorAlias.narrator_id == narrator_id)
        )).scalars().all()

        evaluations = (await session.execute(
            select(JarhTadil).where(JarhTadil.narrator_id == narrator_id)
        )).scalars().all()

        # Hadith this narrator appears in
        hadith_count = (await session.execute(text(
            "SELECT COUNT(DISTINCT hadith_id) FROM chain_narrators WHERE narrator_id = :nid"
        ), {"nid": narrator_id})).scalar()

        return {
            "id": narrator.id,
            "full_name_ar": narrator.full_name_ar,
            "full_name_en": narrator.full_name_en,
            "kunyah": narrator.kunyah,
            "laqab": narrator.laqab,
            "nisbah": narrator.nisbah,
            "birth_year_ah": narrator.birth_year_ah,
            "death_year_ah": narrator.death_year_ah,
            "birth_place": narrator.birth_place,
            "death_place": narrator.death_place,
            "tabaqah": narrator.tabaqah,
            "gender": narrator.gender,
            "entry_type": narrator.entry_type,
            "bio_summary_ar": narrator.bio_summary_ar,
            "reliability_score": narrator.reliability_score,
            "hadith_count": hadith_count,
            "teachers": [{"id": t.id, "name": t.teacher_name_ar, "narrator_id": t.teacher_narrator_id} for t in teachers],
            "students": [{"id": s.id, "name": s.student_name_ar, "narrator_id": s.student_narrator_id} for s in students],
            "aliases": [{"id": a.id, "alias": a.alias_ar} for a in aliases],
            "evaluations": [
                {"id": e.id, "scholar": e.scholar_name_ar, "evaluation": e.evaluation_ar, "type": e.evaluation_type}
                for e in evaluations
            ],
        }


@app.get("/api/narrators/{narrator_id}/graph")
async def get_narrator_graph(narrator_id: int):
    """Get narrator's teacher/student network for graph visualization."""
    async with async_session() as session:
        narrator = (await session.execute(select(Narrator).where(Narrator.id == narrator_id))).scalar_one_or_none()
        if not narrator:
            return {"error": "not found"}, 404

        # Find narrators this person appears with in chains
        connections = (await session.execute(text("""
            WITH my_hadiths AS (
                SELECT DISTINCT hadith_id FROM chain_narrators WHERE narrator_id = :nid
            ),
            co_narrators AS (
                SELECT cn.narrator_id, n.full_name_ar, n.tabaqah, n.death_year_ah,
                    COUNT(DISTINCT cn.hadith_id) as shared_hadith,
                    MIN(cn.position) as typical_position
                FROM chain_narrators cn
                JOIN my_hadiths mh ON mh.hadith_id = cn.hadith_id
                JOIN narrators n ON n.id = cn.narrator_id
                WHERE cn.narrator_id != :nid AND cn.narrator_id IS NOT NULL
                GROUP BY cn.narrator_id, n.full_name_ar, n.tabaqah, n.death_year_ah
                ORDER BY shared_hadith DESC
                LIMIT 30
            )
            SELECT * FROM co_narrators
        """), {"nid": narrator_id})).fetchall()

        # Build nodes and edges
        nodes = [{"id": narrator.id, "name": narrator.full_name_ar, "tabaqah": narrator.tabaqah, "death": narrator.death_year_ah, "center": True}]
        edges = []

        for c in connections:
            nodes.append({"id": c[0], "name": c[1], "tabaqah": c[2], "death": c[3], "center": False})
            edges.append({"source": narrator.id, "target": c[0], "weight": c[4]})

        return {"nodes": nodes, "edges": edges}


@app.get("/api/hadiths")
async def list_hadiths(
    q: str = "",
    book: str = "",
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
):
    async with async_session() as session:
        query = select(Hadith, Book.title_en, Book.title_ar).join(Book, Book.id == Hadith.book_id)
        count_query = select(func.count(Hadith.id))

        if q:
            like = f"%{q}%"
            cond = or_(Hadith.text_ar.ilike(like), Hadith.text_en.ilike(like))
            query = query.where(cond)
            count_query = count_query.where(cond)

        if book:
            query = query.where(Book.title_en == book)
            count_query = count_query.join(Book, Book.id == Hadith.book_id).where(Book.title_en == book)

        total = (await session.execute(count_query)).scalar()
        query = query.order_by(Hadith.id).offset((page - 1) * per_page).limit(per_page)
        result = await session.execute(query)
        rows = result.all()

        return {
            "total": total,
            "page": page,
            "per_page": per_page,
            "pages": (total + per_page - 1) // per_page,
            "data": [
                {
                    "id": h.id,
                    "slug": h.slug,
                    "hadith_no": h.hadith_no,
                    "book_en": title_en,
                    "book_ar": title_ar,
                    "chapter": h.chapter_ar,
                    "text_ar": h.text_ar[:300],
                    "text_en": (h.text_en or "")[:300],
                    "hadith_type": h.hadith_type,
                }
                for h, title_en, title_ar in rows
            ],
        }


@app.get("/api/hadiths/{hadith_id}")
async def get_hadith(hadith_id: int):
    async with async_session() as session:
        result = await session.execute(
            select(Hadith, Book.title_en, Book.title_ar).join(Book, Book.id == Hadith.book_id).where(Hadith.id == hadith_id)
        )
        row = result.one_or_none()
        if not row:
            return {"error": "not found"}, 404

        h, book_en, book_ar = row

        chain = (await session.execute(text("""
            SELECT cn.position, cn.raw_name, cn.narrator_id, cn.similarity_score,
                   n.full_name_ar, n.kunyah, n.tabaqah, n.death_year_ah, n.reliability_score
            FROM chain_narrators cn
            LEFT JOIN narrators n ON n.id = cn.narrator_id
            WHERE cn.hadith_id = :hid
            ORDER BY cn.position DESC
        """), {"hid": hadith_id})).fetchall()

        return {
            "id": h.id,
            "slug": h.slug,
            "hadith_no": h.hadith_no,
            "book_en": book_en,
            "book_ar": book_ar,
            "chapter": h.chapter_ar,
            "text_ar": h.text_ar,
            "text_en": h.text_en,
            "hadith_type": h.hadith_type,
            "chain": [
                {
                    "position": c[0],
                    "raw_name": c[1],
                    "narrator_id": c[2],
                    "similarity": c[3],
                    "full_name_ar": c[4],
                    "kunyah": c[5],
                    "tabaqah": c[6],
                    "death_year_ah": c[7],
                    "reliability_score": c[8],
                }
                for c in chain
            ],
        }


@app.get("/api/stats")
async def get_stats():
    async with async_session() as session:
        narrators = (await session.execute(text("SELECT COUNT(*) FROM narrators"))).scalar()
        hadiths = (await session.execute(text("SELECT COUNT(*) FROM hadiths"))).scalar()
        chain_links = (await session.execute(text("SELECT COUNT(*) FROM chain_narrators"))).scalar()
        matched_links = (await session.execute(text("SELECT COUNT(*) FROM chain_narrators WHERE narrator_id IS NOT NULL"))).scalar()
        evaluations = (await session.execute(text("SELECT COUNT(*) FROM jarh_tadil"))).scalar()
        aliases = (await session.execute(text("SELECT COUNT(*) FROM narrator_aliases"))).scalar()

        books = (await session.execute(text(
            "SELECT b.title_en, b.title_ar, COUNT(h.*) as cnt FROM books b LEFT JOIN hadiths h ON h.book_id=b.id GROUP BY b.id, b.title_en, b.title_ar ORDER BY cnt DESC"
        ))).fetchall()

        tabaqat = (await session.execute(text(
            "SELECT tabaqah, COUNT(*) as cnt FROM narrators WHERE tabaqah IS NOT NULL GROUP BY tabaqah ORDER BY tabaqah"
        ))).fetchall()

        top_scholars = (await session.execute(text(
            "SELECT scholar_name_ar, COUNT(*) as cnt FROM jarh_tadil GROUP BY scholar_name_ar ORDER BY cnt DESC LIMIT 15"
        ))).fetchall()

        return {
            "narrators": narrators,
            "hadiths": hadiths,
            "chain_links": chain_links,
            "matched_links": matched_links,
            "evaluations": evaluations,
            "aliases": aliases,
            "books": [{"title_en": b[0], "title_ar": b[1], "count": b[2]} for b in books],
            "tabaqat": [{"tabaqah": t[0], "count": t[1]} for t in tabaqat],
            "top_scholars": [{"scholar": s[0], "count": s[1]} for s in top_scholars],
        }
