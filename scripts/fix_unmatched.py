"""Fix unmatched chain narrators by using Gemini to find the right match."""

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from google import genai
from sqlalchemy import text

from hadith.config import settings
from hadith.db.session import async_session, engine


async def find_match(client: genai.Client, raw_name: str, candidates: list[tuple[int, str]]) -> tuple[int | None, str]:
    """Ask Gemini which candidate (if any) matches the raw name."""
    if not candidates:
        return None, "no candidates"

    candidate_list = "\n".join(f"{i+1}. [id={c[0]}] {c[1]}" for i, c in enumerate(candidates))
    prompt = (
        f"Which of these narrators from Tahdhib al-Kamal is the same person as '{raw_name}'?\n\n"
        f"{candidate_list}\n\n"
        f"Reply with ONLY the id number, or 'NONE' if none match."
    )

    for attempt in range(3):
        try:
            response = await client.aio.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=genai.types.GenerateContentConfig(temperature=0.0, max_output_tokens=64),
            )
            answer = response.text.strip() if response.text else ""
            if "NONE" in answer.upper():
                return None, "gemini: none"

            # Extract number from response
            import re
            nums = re.findall(r"\d+", answer)
            if nums:
                matched_id = int(nums[0])
                # Check if it's a valid candidate id
                for cid, cname in candidates:
                    if cid == matched_id:
                        return cid, f"gemini: {cname}"
            return None, f"gemini: unparseable '{answer}'"
        except Exception as e:
            if "503" in str(e) or "UNAVAILABLE" in str(e):
                await asyncio.sleep(2 * (attempt + 1))
                continue
            return None, f"error: {e}"
    return None, "max retries"


async def run():
    async with async_session() as session:
        # Get unmatched names with frequency
        result = await session.execute(text("""
            SELECT cn.raw_name, COUNT(*) as freq
            FROM chain_narrators cn
            WHERE cn.narrator_id IS NULL AND cn.raw_name != ''
            GROUP BY cn.raw_name ORDER BY freq DESC
        """))
        unmatched = [(row[0], row[1]) for row in result.fetchall()]
        print(f"Unmatched names: {len(unmatched)}", flush=True)

    client = genai.Client(api_key=settings.gemini_api_key)
    batch_size = 10
    fixed = 0
    not_found = 0
    errors = 0

    for i in range(0, len(unmatched), batch_size):
        batch = unmatched[i: i + batch_size]
        tasks = []

        async with async_session() as session:
            for raw_name, freq in batch:
                # Get top 5 candidates using LIKE on key words
                words = [w for w in raw_name.replace("-", " ").split() if len(w) > 2][:3]
                if not words:
                    tasks.append((raw_name, freq, []))
                    continue

                like_clause = " AND ".join(f"full_name_ar LIKE '%' || :{f'w{j}'} || '%'" for j in range(len(words)))
                params = {f"w{j}": w for j, w in enumerate(words)}

                result = await session.execute(
                    text(f"SELECT id, full_name_ar FROM narrators WHERE {like_clause} LIMIT 5"),
                    params,
                )
                candidates = [(row[0], row[1]) for row in result.fetchall()]

                # Also check aliases
                for w in words[:1]:
                    result = await session.execute(
                        text("SELECT n.id, n.full_name_ar FROM narrator_aliases na JOIN narrators n ON n.id=na.narrator_id WHERE na.alias_ar LIKE '%' || :w || '%' LIMIT 5"),
                        {"w": w},
                    )
                    candidates.extend((row[0], row[1]) for row in result.fetchall())

                # Dedupe
                seen = set()
                deduped = []
                for c in candidates:
                    if c[0] not in seen:
                        seen.add(c[0])
                        deduped.append(c)

                tasks.append((raw_name, freq, deduped[:5]))

        # Run Gemini calls concurrently
        async def process_one(raw_name, freq, candidates):
            if not candidates:
                return raw_name, None, "no candidates"
            matched_id, reason = await find_match(client, raw_name, candidates)
            return raw_name, matched_id, reason

        results = await asyncio.gather(*[process_one(rn, f, c) for rn, f, c in tasks])

        # Store results
        async with async_session() as session:
            for raw_name, matched_id, reason in results:
                if matched_id:
                    await session.execute(
                        text("UPDATE narrator_name_cache SET narrator_id=:nid, similarity_score=1.0 WHERE raw_name=:name"),
                        {"nid": matched_id, "name": raw_name},
                    )
                    await session.execute(
                        text("UPDATE chain_narrators SET narrator_id=:nid, similarity_score=1.0 WHERE raw_name=:name AND narrator_id IS NULL"),
                        {"nid": matched_id, "name": raw_name},
                    )
                    fixed += 1
                elif "error" in reason or "retries" in reason:
                    errors += 1
                else:
                    not_found += 1
            await session.commit()

        done = min(i + batch_size, len(unmatched))
        print(f"  {done}/{len(unmatched)} — fixed={fixed}, not_found={not_found}, errors={errors}", flush=True)
        await asyncio.sleep(0.3)

    # Final stats
    async with async_session() as session:
        result = await session.execute(text("SELECT COUNT(*) as total, COUNT(narrator_id) as matched FROM chain_narrators"))
        row = result.fetchone()
        print(f"\nDone! Chain links: {row[0]} total, {row[1]} matched ({row[1]*100//row[0]}%)", flush=True)

    await engine.dispose()


if __name__ == "__main__":
    if not settings.gemini_api_key:
        print("Set GEMINI_API_KEY")
        sys.exit(1)
    asyncio.run(run())
