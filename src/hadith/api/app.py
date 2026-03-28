from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select, text

from hadith.db.models import JarhTadil, Narrator, NarratorAlias, NarratorStudent, NarratorTeacher
from hadith.db.session import async_session

app = FastAPI(title="Hadith Narrator API")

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
            "teachers": [{"id": t.id, "name": t.teacher_name_ar, "narrator_id": t.teacher_narrator_id} for t in teachers],
            "students": [{"id": s.id, "name": s.student_name_ar, "narrator_id": s.student_narrator_id} for s in students],
            "aliases": [{"id": a.id, "alias": a.alias_ar} for a in aliases],
            "evaluations": [
                {"id": e.id, "scholar": e.scholar_name_ar, "evaluation": e.evaluation_ar, "type": e.evaluation_type}
                for e in evaluations
            ],
        }


@app.get("/api/stats")
async def get_stats():
    async with async_session() as session:
        narrators = (await session.execute(text("SELECT COUNT(*) FROM narrators"))).scalar()
        teachers = (await session.execute(text("SELECT COUNT(*) FROM narrator_teachers"))).scalar()
        students = (await session.execute(text("SELECT COUNT(*) FROM narrator_students"))).scalar()
        evaluations = (await session.execute(text("SELECT COUNT(*) FROM jarh_tadil"))).scalar()
        aliases = (await session.execute(text("SELECT COUNT(*) FROM narrator_aliases"))).scalar()

        tabaqat = (await session.execute(text(
            "SELECT tabaqah, COUNT(*) as cnt FROM narrators WHERE tabaqah IS NOT NULL GROUP BY tabaqah ORDER BY tabaqah"
        ))).fetchall()

        top_scholars = (await session.execute(text(
            "SELECT scholar_name_ar, COUNT(*) as cnt FROM jarh_tadil GROUP BY scholar_name_ar ORDER BY cnt DESC LIMIT 15"
        ))).fetchall()

        return {
            "narrators": narrators,
            "teacher_links": teachers,
            "student_links": students,
            "evaluations": evaluations,
            "aliases": aliases,
            "tabaqat": [{"tabaqah": t[0], "count": t[1]} for t in tabaqat],
            "top_scholars": [{"scholar": s[0], "count": s[1]} for s in top_scholars],
        }
