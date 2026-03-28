"""Find and retry narrator entries that failed during initial ingestion."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from google import genai
from sqlalchemy import text

from hadith.config import settings
from hadith.db.models import JarhTadil, Narrator, NarratorAlias, NarratorStudent, NarratorTeacher
from hadith.db.session import async_session, engine
from hadith.ingestion.openiti_parser import parse_biographies
from hadith.nlp.gemini import extract_batch


async def get_existing_raw_texts() -> set[str]:
    """Get first 100 chars of each raw_text in DB to match against."""
    async with async_session() as session:
        result = await session.execute(text("SELECT LEFT(raw_text, 100) FROM narrators"))
        return {row[0] for row in result.fetchall() if row[0]}


async def store_narrator(session, data: dict, raw_text: str, entry_type: str) -> int | None:
    if isinstance(data, list):
        data = data[0] if data else {}
    if not data or not data.get("full_name_ar"):
        return None

    narrator = Narrator(
        full_name_ar=data["full_name_ar"],
        entry_type=entry_type,
        kunyah=data.get("kunyah"),
        laqab=data.get("laqab"),
        nisbah=data.get("nisbah"),
        birth_year_ah=data.get("birth_year_ah"),
        death_year_ah=data.get("death_year_ah"),
        birth_place=data.get("birth_place"),
        death_place=data.get("death_place"),
        tabaqah=data.get("tabaqah"),
        gender=data.get("gender", "male"),
        bio_summary_ar=data.get("bio_summary_ar"),
        raw_text=raw_text,
        gemini_response=data,
    )
    session.add(narrator)
    await session.flush()

    for alias in data.get("aliases") or []:
        if alias:
            session.add(NarratorAlias(narrator_id=narrator.id, alias_ar=alias))
    for teacher in data.get("teachers") or []:
        if teacher:
            session.add(NarratorTeacher(narrator_id=narrator.id, teacher_name_ar=teacher))
    for student in data.get("students") or []:
        if student:
            session.add(NarratorStudent(narrator_id=narrator.id, student_name_ar=student))
    for jt in data.get("jarh_tadil") or []:
        if jt and jt.get("scholar") and jt.get("evaluation"):
            session.add(JarhTadil(
                narrator_id=narrator.id,
                scholar_name_ar=jt["scholar"],
                evaluation_ar=jt["evaluation"],
                evaluation_type=jt.get("type", "mixed"),
            ))
    return narrator.id


async def run():
    print("Parsing entries...")
    entries = parse_biographies("data/tahdhib_kamal.mARkdown")
    print(f"Total entries in file: {len(entries)}")

    print("Finding entries missing from DB...")
    existing = await get_existing_raw_texts()
    missing = [e for e in entries if e.raw_text[:100] not in existing]
    print(f"Missing: {len(missing)} entries")

    if not missing:
        print("Nothing to retry!")
        return

    for i, e in enumerate(missing):
        print(f"  Missing #{i+1}: entry_num={e.number} type={e.entry_type} chars={len(e.raw_text)} header={e.header[:60]}")

    client = genai.Client(api_key=settings.gemini_api_key)
    indexed = [(i, e.raw_text) for i, e in enumerate(missing)]

    # Use smaller batch size for retries to reduce pressure
    batch_size = 10
    success = 0
    failed = 0
    failed_entries = []

    for batch_start in range(0, len(indexed), batch_size):
        batch = indexed[batch_start : batch_start + batch_size]
        print(f"\n  Batch {batch_start // batch_size + 1}/{(len(indexed) + batch_size - 1) // batch_size}...")

        results = await extract_batch(batch, client, batch_size=batch_size)

        async with async_session() as session:
            for idx, data in results:
                entry = missing[idx]
                try:
                    if data:
                        nid = await store_narrator(session, data, entry.raw_text, entry.entry_type)
                        if nid:
                            success += 1
                            print(f"    OK: #{entry.number} {data.get('full_name_ar', '?')}")
                        else:
                            failed += 1
                            failed_entries.append(entry)
                            print(f"    FAIL (no name): #{entry.number} header={entry.header[:60]}")
                    else:
                        failed += 1
                        failed_entries.append(entry)
                        print(f"    FAIL (no data): #{entry.number} type={entry.entry_type} chars={len(entry.raw_text)} header={entry.header[:60]}")
                except Exception as e:
                    failed += 1
                    failed_entries.append(entry)
                    print(f"    FAIL (error): #{entry.number} {e}")
            await session.commit()

    print(f"\nRetry done! Success: {success}, Still failed: {failed}")
    if failed_entries:
        print(f"\nPermanently failed entries:")
        for e in failed_entries:
            print(f"  #{e.number} [{e.entry_type}] chars={len(e.raw_text)} {e.header[:80]}")
    async with async_session() as session:
        result = await session.execute(text("SELECT COUNT(*) FROM narrators"))
        print(f"Total narrators in DB: {result.scalar()}")
    await engine.dispose()


if __name__ == "__main__":
    if not settings.gemini_api_key:
        print("Error: Set GEMINI_API_KEY in .env")
        sys.exit(1)
    asyncio.run(run())
