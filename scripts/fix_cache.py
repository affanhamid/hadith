"""Fix unmatched cache entries by cleaning names and re-matching."""

import asyncio
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy import text
from hadith.db.session import async_session, engine


def clean_variants(raw_name: str) -> list[str]:
    """Generate cleaned name variants for matching."""
    variants = []

    # Original
    variants.append(raw_name)

    # Strip after dash (take both sides)
    if " - " in raw_name:
        parts = raw_name.split(" - ")
        variants.extend(p.strip() for p in parts if p.strip())

    if "-" in raw_name and " - " not in raw_name:
        parts = raw_name.split("-")
        variants.extend(p.strip() for p in parts if p.strip())

    # Remove parenthetical notes
    cleaned = re.sub(r"\([^)]*\)", "", raw_name).strip()
    if cleaned != raw_name:
        variants.append(cleaned)

    # Remove common suffixes/prefixes that hurt matching
    for suffix in ["الصحابي", "رضي الله عنه", "رضي الله عنها", "صلى الله عليه وسلم"]:
        cleaned = raw_name.replace(suffix, "").strip()
        if cleaned != raw_name:
            variants.append(cleaned)

    return list(dict.fromkeys(variants))  # dedupe preserving order


async def run():
    async with async_session() as session:
        await session.execute(text("SET pg_trgm.similarity_threshold = 0.4"))

        # Get all unmatched entries
        result = await session.execute(
            text("SELECT raw_name FROM narrator_name_cache WHERE narrator_id IS NULL")
        )
        unmatched = [row[0] for row in result.fetchall()]
        print(f"Unmatched entries: {len(unmatched)}", flush=True)

        fixed = 0
        still_unmatched = 0

        for i in range(0, len(unmatched), 100):
            chunk = unmatched[i: i + 100]

            for raw_name in chunk:
                variants = clean_variants(raw_name)
                best_id = None
                best_sim = 0.0

                for variant in variants:
                    if not variant or len(variant) < 3:
                        continue

                    # Check narrators
                    result = await session.execute(
                        text("""
                            SELECT id, similarity(full_name_ar, :name) as sim
                            FROM narrators WHERE full_name_ar % :name
                            ORDER BY sim DESC LIMIT 1
                        """),
                        {"name": variant},
                    )
                    row = result.fetchone()
                    if row and row[1] > best_sim:
                        best_id, best_sim = row[0], row[1]

                    # Check aliases
                    result = await session.execute(
                        text("""
                            SELECT n.id, similarity(na.alias_ar, :name) as sim
                            FROM narrator_aliases na JOIN narrators n ON n.id = na.narrator_id
                            WHERE na.alias_ar % :name
                            ORDER BY sim DESC LIMIT 1
                        """),
                        {"name": variant},
                    )
                    row = result.fetchone()
                    if row and row[1] > best_sim:
                        best_id, best_sim = row[0], row[1]

                if best_id and best_sim >= 0.7:
                    await session.execute(
                        text("UPDATE narrator_name_cache SET narrator_id = :nid, similarity_score = :sim WHERE raw_name = :name"),
                        {"nid": best_id, "sim": best_sim, "name": raw_name},
                    )
                    fixed += 1
                else:
                    still_unmatched += 1

            await session.commit()
            print(f"  {min(i + 100, len(unmatched))}/{len(unmatched)} — fixed={fixed}, still_unmatched={still_unmatched}", flush=True)

    # Update hadith chain links with newly matched narrators
    print("\nUpdating hadith chain links...", flush=True)
    async with async_session() as session:
        result = await session.execute(text("""
            UPDATE chain_narrators cn
            SET narrator_id = nc.narrator_id, similarity_score = nc.similarity_score
            FROM narrator_name_cache nc
            WHERE cn.raw_name = nc.raw_name
            AND cn.narrator_id IS NULL
            AND nc.narrator_id IS NOT NULL
        """))
        await session.commit()
        print(f"  Updated {result.rowcount} chain links", flush=True)

    # Final stats
    async with async_session() as session:
        result = await session.execute(text("""
            SELECT COUNT(*) as total, COUNT(narrator_id) as matched
            FROM chain_narrators
        """))
        row = result.fetchone()
        print(f"\nChain links: {row[0]} total, {row[1]} matched ({row[1]*100//row[0]}%)", flush=True)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
