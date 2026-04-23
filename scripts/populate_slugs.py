"""Populate hadiths.slug with identifiers like Bu.1.1, Ma.4.2.

Format: {prefix}.{kitab_no}.{hadith_no_in_kitab}
- For Sittah collections: enumerate kitabs by MIN(hadith.id) within the book,
  then enumerate hadiths within each kitab by hadith.id.
- For Muwatta: parse existing hadith_no ("Book X, Hadith Y") directly.
"""

import argparse
import asyncio
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy import text

from hadith.db.session import async_session, engine

BOOK_PREFIX = {
    "Sahih Bukhari": "Bu",
    "Sahih Muslim": "Mu",
    "Sunan Abi Da'ud": "AD",
    "Jami' al-Tirmidhi": "Ti",
    "Sunan an-Nasa'i": "Na",
    "Sunan Ibn Majah": "IM",
    "Muwatta Malik": "Ma",
    "Sunan ad-Darimi": "Da",
}

# Collections where hadith_no already encodes "Book X, Hadith Y" (from sunnah.com scrape)
REF_PARSED_COLLECTIONS = {"Muwatta Malik", "Sunan ad-Darimi"}

REF_RE = re.compile(r"Book\s+(\d+),\s*Hadith\s+(\d+)")


async def main(dry_run: bool = False):
    async with async_session() as s:
        books = (await s.execute(text("SELECT id, title_en FROM books"))).fetchall()
        book_map = {b[0]: b[1] for b in books}

        updates: list[tuple[int, str]] = []

        for book_id, title_en in book_map.items():
            prefix = BOOK_PREFIX.get(title_en)
            if not prefix:
                print(f"Skipping unknown book: {title_en}")
                continue

            if title_en in REF_PARSED_COLLECTIONS:
                # Parse "Book X, Hadith Y" from hadith_no
                rows = (await s.execute(
                    text("SELECT id, hadith_no FROM hadiths WHERE book_id=:bid ORDER BY id"),
                    {"bid": book_id},
                )).fetchall()
                added = 0
                for hid, hno in rows:
                    m = REF_RE.search(hno or "")
                    if not m:
                        continue
                    slug = f"{prefix}.{int(m.group(1))}.{int(m.group(2))}"
                    updates.append((hid, slug))
                    added += 1
                print(f"  {title_en}: {added} slugs prepared")
                continue

            # Sittah: enumerate kitabs by MIN(id) per chapter_ar
            chapters = (await s.execute(text("""
                SELECT chapter_ar, MIN(id) as first_id
                FROM hadiths
                WHERE book_id = :bid AND chapter_ar IS NOT NULL
                GROUP BY chapter_ar
                ORDER BY first_id
            """), {"bid": book_id})).fetchall()

            chapter_to_no = {ch[0]: i + 1 for i, ch in enumerate(chapters)}

            # Enumerate hadiths within each kitab by id
            rows = (await s.execute(text("""
                SELECT id, chapter_ar FROM hadiths
                WHERE book_id = :bid
                ORDER BY chapter_ar, id
            """), {"bid": book_id})).fetchall()

            in_chapter_counter: dict[str, int] = {}
            book_count = 0
            for hid, chapter_ar in rows:
                if not chapter_ar:
                    continue
                kitab_no = chapter_to_no[chapter_ar]
                in_chapter_counter[chapter_ar] = in_chapter_counter.get(chapter_ar, 0) + 1
                h_no = in_chapter_counter[chapter_ar]
                slug = f"{prefix}.{kitab_no}.{h_no}"
                updates.append((hid, slug))
                book_count += 1
            print(f"  {title_en}: {book_count} slugs across {len(chapters)} kitabs")

        # Disambiguate duplicates by appending a/b/c suffixes in insertion order
        seen: dict[str, int] = {}
        final: list[tuple[int, str]] = []
        for hid, slug in updates:
            seen[slug] = seen.get(slug, 0) + 1
        # Pass 2: apply suffix only when slug has >1 occurrence
        counter: dict[str, int] = {}
        for hid, slug in updates:
            if seen[slug] > 1:
                counter[slug] = counter.get(slug, 0) + 1
                idx = counter[slug] - 1
                suffix = chr(ord("a") + idx) if idx < 26 else f"-{idx + 1}"
                final.append((hid, f"{slug}{suffix}"))
            else:
                final.append((hid, slug))
        updates = final
        dupe_count = sum(1 for v in seen.values() if v > 1)
        print(f"\nTotal: {len(updates)} slugs ({dupe_count} duplicates disambiguated)")

        if dry_run:
            print("DRY RUN — sample:")
            for hid, slug in updates[:5]:
                print(f"  id={hid} → {slug}")
            for hid, slug in updates[-5:]:
                print(f"  id={hid} → {slug}")
            await engine.dispose()
            return

        # Batched update
        batch = 500
        for i in range(0, len(updates), batch):
            chunk = updates[i:i + batch]
            await s.execute(
                text("UPDATE hadiths SET slug = v.slug FROM (VALUES " +
                     ",".join(f"({hid}, '{slug}')" for hid, slug in chunk) +
                     ") AS v(id, slug) WHERE hadiths.id = v.id")
            )
            await s.commit()
            print(f"  wrote {min(i + batch, len(updates))}/{len(updates)}", flush=True)

    await engine.dispose()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    asyncio.run(main(dry_run=args.dry_run))
