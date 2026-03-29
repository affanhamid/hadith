"""Fix unmatched chain narrators - round 2, better candidate search."""

import asyncio
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from google import genai
from sqlalchemy import text

from hadith.config import settings
from hadith.db.session import async_session, engine

SKIP_WORDS = {"بن", "ابن", "بنت", "أبو", "أبي", "أم", "عبد", "مولى", "صاحب"}


def get_key_words(name: str) -> list[str]:
    """Extract meaningful words from a name, skipping common particles."""
    words = name.replace("-", " ").split()
    return [w for w in words if w not in SKIP_WORDS and len(w) > 2][:3]


async def find_candidates(session, raw_name: str) -> list[tuple[int, str]]:
    """Find narrator candidates using multiple search strategies."""
    candidates = {}

    key_words = get_key_words(raw_name)
    if not key_words:
        return []

    # Strategy 1: LIKE with key words on narrators
    for word in key_words[:2]:
        result = await session.execute(
            text("SELECT id, full_name_ar FROM narrators WHERE full_name_ar LIKE '%' || :w || '%' AND entry_type='main' LIMIT 10"),
            {"w": word},
        )
        for row in result.fetchall():
            candidates[row[0]] = row[1]

    # Strategy 2: LIKE on aliases
    for word in key_words[:2]:
        result = await session.execute(
            text("SELECT n.id, n.full_name_ar FROM narrator_aliases na JOIN narrators n ON n.id=na.narrator_id WHERE na.alias_ar LIKE '%' || :w || '%' LIMIT 10"),
            {"w": word},
        )
        for row in result.fetchall():
            candidates[row[0]] = row[1]

    # Strategy 3: trigram with low threshold
    await session.execute(text("SET pg_trgm.similarity_threshold = 0.2"))
    result = await session.execute(
        text("SELECT id, full_name_ar, similarity(full_name_ar, :name) as sim FROM narrators WHERE full_name_ar % :name ORDER BY sim DESC LIMIT 5"),
        {"name": raw_name},
    )
    for row in result.fetchall():
        candidates[row[0]] = row[1]

    return [(k, v) for k, v in list(candidates.items())[:8]]


async def ask_gemini(client, raw_name: str, candidates: list[tuple[int, str]]) -> int | None:
    """Ask Gemini to pick the right narrator."""
    if not candidates:
        return None

    cand_text = "\n".join(f"  {c[0]}: {c[1]}" for c in candidates)
    prompt = f"Which narrator from Tahdhib al-Kamal is '{raw_name}'? Reply with ONLY the id number, or NONE.\n\n{cand_text}"

    for attempt in range(3):
        try:
            response = await client.aio.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=genai.types.GenerateContentConfig(temperature=0.0, max_output_tokens=32),
            )
            answer = response.text.strip() if response.text else ""
            if "NONE" in answer.upper():
                return None
            nums = re.findall(r"\d+", answer)
            if nums:
                nid = int(nums[0])
                if any(c[0] == nid for c in candidates):
                    return nid
            return None
        except:
            await asyncio.sleep(2 * (attempt + 1))
    return None


async def run():
    async with async_session() as session:
        result = await session.execute(text("""
            SELECT cn.raw_name, COUNT(*) as freq
            FROM chain_narrators cn WHERE cn.narrator_id IS NULL AND cn.raw_name != ''
            GROUP BY cn.raw_name ORDER BY freq DESC
        """))
        unmatched = [(row[0], row[1]) for row in result.fetchall()]
    print(f"Unmatched: {len(unmatched)}", flush=True)

    client = genai.Client(api_key=settings.gemini_api_key)
    fixed = 0
    not_found = 0

    for i in range(0, len(unmatched), 10):
        batch = unmatched[i: i + 10]

        async with async_session() as session:
            batch_tasks = []
            for raw_name, freq in batch:
                candidates = await find_candidates(session, raw_name)
                batch_tasks.append((raw_name, freq, candidates))

        # Gemini calls concurrently
        gemini_tasks = [ask_gemini(client, rn, c) for rn, f, c in batch_tasks]
        results = await asyncio.gather(*gemini_tasks)

        async with async_session() as session:
            for (raw_name, freq, _), matched_id in zip(batch_tasks, results):
                if matched_id:
                    await session.execute(text("UPDATE narrator_name_cache SET narrator_id=:nid, similarity_score=1.0 WHERE raw_name=:name"), {"nid": matched_id, "name": raw_name})
                    await session.execute(text("UPDATE chain_narrators SET narrator_id=:nid, similarity_score=1.0 WHERE raw_name=:name AND narrator_id IS NULL"), {"nid": matched_id, "name": raw_name})
                    fixed += 1
                else:
                    not_found += 1
            await session.commit()

        done = min(i + 10, len(unmatched))
        print(f"  {done}/{len(unmatched)} — fixed={fixed}, not_found={not_found}", flush=True)
        await asyncio.sleep(0.3)

    async with async_session() as session:
        result = await session.execute(text("SELECT COUNT(*) as total, COUNT(narrator_id) as matched FROM chain_narrators"))
        row = result.fetchone()
        print(f"\nDone! Chain links: {row[0]} total, {row[1]} matched ({row[1]*100//row[0]}%)", flush=True)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
