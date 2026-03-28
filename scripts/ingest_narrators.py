"""Ingest narrator biographies from Tahdhib al-Kamal into PostgreSQL."""

import argparse
import asyncio
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from google import genai
from sqlalchemy import text

from hadith.config import settings
from hadith.db.models import JarhTadil, Narrator, NarratorAlias, NarratorStudent, NarratorTeacher
from hadith.db.session import async_session, engine
from hadith.ingestion.openiti_parser import parse_biographies
from hadith.nlp.gemini import extract_batch


async def store_narrator(session, data: dict, raw_text: str, entry_type: str = "main") -> int | None:
    """Store a single narrator and related records. Returns narrator id."""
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


async def run(filepath: str, test: bool = False, offset: int = 0, limit: int | None = None):
    print(f"Parsing {filepath}...")
    entries = parse_biographies(filepath)

    print(f"Found {len(entries)} entries (main={sum(1 for e in entries if e.entry_type == 'main')}, secondary={sum(1 for e in entries if e.entry_type == 'secondary')}, cross_ref={sum(1 for e in entries if e.entry_type == 'cross_ref')})")

    # Apply offset and limit
    entries = entries[offset:]
    if limit:
        entries = entries[:limit]
    if test:
        entries = entries[:5]

    print(f"Processing {len(entries)} entries (offset={offset})...")

    client = genai.Client(api_key=settings.gemini_api_key)

    # Prepare (index, raw_text) pairs
    indexed_entries = [(i, e.raw_text) for i, e in enumerate(entries)]

    # Extract in batches
    batch_size = settings.gemini_batch_size
    total = len(indexed_entries)
    success = 0
    failed = 0

    for batch_start in range(0, total, batch_size):
        batch = indexed_entries[batch_start : batch_start + batch_size]
        print(f"  Batch {batch_start // batch_size + 1}/{(total + batch_size - 1) // batch_size} ({len(batch)} entries)...")

        results = await extract_batch(batch, client, batch_size=batch_size)

        async with async_session() as session:
            for idx, data in results:
                entry = entries[idx]
                try:
                    if data:
                        narrator_id = await store_narrator(session, data, entry.raw_text, entry.entry_type)
                        if narrator_id:
                            success += 1
                        else:
                            failed += 1
                            print(f"    #{entry.number} failed to store")
                    else:
                        failed += 1
                        print(f"    #{entry.number} extraction failed")
                except Exception as e:
                    failed += 1
                    print(f"    #{entry.number} error: {e}")
            await session.commit()
        print(f"    Progress: {success + failed}/{total} (success={success}, failed={failed})")

    print(f"\nDone! Success: {success}, Failed: {failed}")

    # Show stats
    async with async_session() as session:
        result = await session.execute(text("SELECT COUNT(*) FROM narrators"))
        count = result.scalar()
        print(f"Total narrators in DB: {count}")

    await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="Ingest narrators from Tahdhib al-Kamal")
    parser.add_argument("filepath", nargs="?", default="data/tahdhib_kamal.mARkdown")
    parser.add_argument("--test", action="store_true", help="Process only 5 entries")
    parser.add_argument("--offset", type=int, default=0, help="Skip first N entries")
    parser.add_argument("--limit", type=int, default=None, help="Process at most N entries")
    args = parser.parse_args()

    if not settings.gemini_api_key:
        print("Error: Set GEMINI_API_KEY in .env file")
        sys.exit(1)

    asyncio.run(run(args.filepath, test=args.test, offset=args.offset, limit=args.limit))


if __name__ == "__main__":
    main()
