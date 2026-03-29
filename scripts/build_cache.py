"""Build narrator name cache in bulk using SQL."""

import asyncio
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy import text
from hadith.db.session import async_session, engine


def extract_ar(name: str) -> str:
    ar = re.search(r"[\u0600-\u06FF][^\)]*", name)
    if ar:
        txt = ar.group(0).strip()
        txt = re.sub(r"\s*\(?\s*رضي الله عنه.*", "", txt)
        return txt.strip()
    return ""


async def run():
    # Load Sanadset names
    with open("data/sanadset/all_rawis.csv", "r") as f:
        rawis = list(csv.DictReader(f))

    names = set()
    for r in rawis:
        ar = extract_ar(r["name"])
        if ar:
            names.add(ar)

    print(f"Total unique names: {len(names)}", flush=True)

    # Check what's already cached
    async with async_session() as session:
        result = await session.execute(text("SELECT raw_name FROM narrator_name_cache"))
        cached = {row[0] for row in result.fetchall()}

    to_match = names - cached
    print(f"Already cached: {len(cached)}, need to match: {len(to_match)}", flush=True)

    if not to_match:
        print("All names already cached!")
        await engine.dispose()
        return

    # Process in chunks of 200 — one big SQL per chunk
    to_match = list(to_match)
    async with async_session() as session:
        await session.execute(text("SET pg_trgm.similarity_threshold = 0.4"))

        for i in range(0, len(to_match), 200):
            chunk = to_match[i : i + 200]

            # Build a big UNION ALL query for narrator matches
            parts = []
            params = {}
            for j, name in enumerate(chunk):
                p = f"n{j}"
                params[p] = name
                parts.append(f"""
                    (SELECT :{p} as raw_name, id as narrator_id, similarity(full_name_ar, :{p}) as sim
                     FROM narrators WHERE full_name_ar % :{p} ORDER BY sim DESC LIMIT 1)
                """)

            # Run narrator matches
            narrator_sql = " UNION ALL ".join(parts)
            result = await session.execute(text(narrator_sql), params)
            narrator_matches = {row[0]: (row[1], row[2]) for row in result.fetchall()}

            # Also check aliases for unmatched or low-sim
            alias_parts = []
            alias_params = {}
            for j, name in enumerate(chunk):
                p = f"a{j}"
                alias_params[p] = name
                alias_parts.append(f"""
                    (SELECT :{p} as raw_name, n.id as narrator_id, similarity(na.alias_ar, :{p}) as sim
                     FROM narrator_aliases na JOIN narrators n ON n.id = na.narrator_id
                     WHERE na.alias_ar % :{p} ORDER BY sim DESC LIMIT 1)
                """)

            alias_sql = " UNION ALL ".join(alias_parts)
            result = await session.execute(text(alias_sql), alias_params)
            alias_matches = {row[0]: (row[1], row[2]) for row in result.fetchall()}

            # Merge — take best match from either source
            for name in chunk:
                n_match = narrator_matches.get(name, (None, 0.0))
                a_match = alias_matches.get(name, (None, 0.0))
                best = n_match if (n_match[1] or 0) >= (a_match[1] or 0) else a_match

                await session.execute(
                    text("INSERT INTO narrator_name_cache (raw_name, narrator_id, similarity_score) VALUES (:name, :nid, :sim) ON CONFLICT (raw_name) DO NOTHING"),
                    {"name": name, "nid": best[0], "sim": best[1] if best[0] else None},
                )

            await session.commit()
            print(f"  {min(i + 200, len(to_match))}/{len(to_match)} matched", flush=True)

    # Stats
    async with async_session() as session:
        result = await session.execute(text("""
            SELECT COUNT(*) as total,
              COUNT(narrator_id) as matched,
              ROUND(AVG(similarity_score)::numeric, 3) as avg_sim
            FROM narrator_name_cache
        """))
        row = result.fetchone()
        print(f"\nDone! Total: {row[0]}, Matched: {row[1]}, Avg sim: {row[2]}")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
