"""Apply canonical overrides for bad trigram matches on common Muwatta narrators.

Updates narrator_name_cache + chain_narrators (Muwatta-scoped) to point to
the correct narrator for ~10 hotspots that trigram matching got wrong.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy import text

from hadith.db.session import async_session, engine


# raw_name → canonical narrator id (verified manually against narrators table)
OVERRIDES = {
    "مالك": 11504,             # Malik ibn Anas, d. 179
    "عائشة": 11121,            # Aisha bint Abi Bakr, sahabi
    "عبد الله بن عباس": 9920,  # Ibn Abbas, sahabi
    "يحيى بن سعيد": 10972,     # Yahya ibn Sa'id al-Ansari, tabi'i
    "عبد الله بن عمر": 3748,   # Ibn Umar, sahabi
}


async def main():
    async with async_session() as s:
        for raw_name, nid in OVERRIDES.items():
            # Upsert cache entry
            await s.execute(text("""
                INSERT INTO narrator_name_cache (raw_name, narrator_id, similarity_score)
                VALUES (:name, :nid, 1.0)
                ON CONFLICT (raw_name) DO UPDATE SET narrator_id = :nid, similarity_score = 1.0
            """), {"name": raw_name, "nid": nid})

            # Update chain_narrators rows with this raw_name in Muwatta
            updated = await s.execute(text("""
                UPDATE chain_narrators
                SET narrator_id = :nid, similarity_score = 1.0
                WHERE raw_name = :name
                  AND hadith_id IN (SELECT id FROM hadiths WHERE book_id = 13)
            """), {"name": raw_name, "nid": nid})
            print(f"  {raw_name} → {nid}: {updated.rowcount} chain rows updated")

        await s.commit()

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
