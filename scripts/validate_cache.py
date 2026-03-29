"""Validate narrator name cache using Gemini to confirm/reject trigram matches."""

import asyncio
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from google import genai
from sqlalchemy import text

from hadith.config import settings
from hadith.db.session import async_session, engine

PROMPT_TEMPLATE = (
    "Are these the same hadith narrator? Reply with ONLY 'YES' or 'NO'.\n\n"
    "Name 1: {raw_name}\n"
    "Name 2: {tahdhib_name} (kunyah: {kunyah}, nisbah: {nisbah}, death: {death_year} AH)"
)


async def validate_batch(entries: list[dict], client: genai.Client) -> list[dict]:
    """Validate a batch of matches concurrently."""

    async def validate_one(entry: dict) -> dict:
        prompt = PROMPT_TEMPLATE.format(
            raw_name=entry["raw_name"],
            tahdhib_name=entry["full_name_ar"],
            kunyah=entry["kunyah"] or "unknown",
            nisbah=entry["nisbah"] or "unknown",
            death_year=entry["death_year_ah"] or "unknown",
        )
        for attempt in range(3):
            try:
                response = await client.aio.models.generate_content(
                    model=settings.gemini_model,
                    contents=prompt,
                    config=genai.types.GenerateContentConfig(
                        temperature=0.0,
                        max_output_tokens=256,
                    ),
                )
                text = response.text
                if not text:
                    await asyncio.sleep(1)
                    continue
                answer = text.strip().upper()
                is_match = "YES" in answer
                return {**entry, "gemini_match": is_match, "gemini_confidence": 1.0 if is_match else 0.0, "gemini_reason": text.strip()[:200]}
            except Exception as e:
                if "503" in str(e) or "UNAVAILABLE" in str(e):
                    await asyncio.sleep(2 * (attempt + 1))
                    continue
                return {**entry, "gemini_match": None, "gemini_confidence": 0, "gemini_reason": str(e)}
        return {**entry, "gemini_match": None, "gemini_confidence": 0, "gemini_reason": "max retries"}

    tasks = [validate_one(e) for e in entries]
    return await asyncio.gather(*tasks)


async def run():
    # Load all matched cache entries with narrator info
    async with async_session() as session:
        result = await session.execute(text("""
            SELECT nc.raw_name, nc.narrator_id, nc.similarity_score,
                   n.full_name_ar, n.kunyah, n.nisbah, n.death_year_ah
            FROM narrator_name_cache nc
            JOIN narrators n ON n.id = nc.narrator_id
            WHERE nc.narrator_id IS NOT NULL
            ORDER BY nc.similarity_score ASC
        """))
        entries = [
            {"raw_name": r[0], "narrator_id": r[1], "sim": r[2],
             "full_name_ar": r[3], "kunyah": r[4], "nisbah": r[5], "death_year_ah": r[6]}
            for r in result.fetchall()
        ]

    # Check what's already validated
    async with async_session() as session:
        await session.execute(text("""
            CREATE TABLE IF NOT EXISTS cache_validation (
                raw_name TEXT PRIMARY KEY,
                narrator_id INTEGER,
                trigram_sim FLOAT,
                gemini_match BOOLEAN,
                gemini_confidence FLOAT,
                gemini_reason TEXT
            )
        """))
        await session.commit()

        result = await session.execute(text("SELECT raw_name FROM cache_validation"))
        already_done = {r[0] for r in result.fetchall()}

    entries = [e for e in entries if e["raw_name"] not in already_done]
    print(f"Total to validate: {len(entries)} (skipping {len(already_done)} already done)", flush=True)

    if not entries:
        print("All validated!")
        await engine.dispose()
        return

    client = genai.Client(api_key=settings.gemini_api_key)
    batch_size = 60
    total_match = 0
    total_reject = 0
    total_error = 0

    for i in range(0, len(entries), batch_size):
        batch = entries[i: i + batch_size]
        results = await validate_batch(batch, client)

        async with async_session() as session:
            for r in results:
                if r["gemini_match"] is True:
                    total_match += 1
                elif r["gemini_match"] is False:
                    total_reject += 1
                else:
                    total_error += 1

                await session.execute(
                    text("""INSERT INTO cache_validation (raw_name, narrator_id, trigram_sim, gemini_match, gemini_confidence, gemini_reason)
                            VALUES (:raw_name, :nid, :sim, :match, :conf, :reason)
                            ON CONFLICT (raw_name) DO NOTHING"""),
                    {"raw_name": r["raw_name"], "nid": r["narrator_id"], "sim": r["sim"],
                     "match": r["gemini_match"], "conf": r["gemini_confidence"], "reason": r["gemini_reason"]},
                )
            await session.commit()

        done = min(i + batch_size, len(entries))
        print(f"  {done}/{len(entries)} — match={total_match} reject={total_reject} error={total_error}", flush=True)

        await asyncio.sleep(0.3)

    # Summary
    async with async_session() as session:
        result = await session.execute(text("""
            SELECT
                COUNT(*) as total,
                COUNT(*) FILTER (WHERE gemini_match = true) as confirmed,
                COUNT(*) FILTER (WHERE gemini_match = false) as rejected,
                COUNT(*) FILTER (WHERE gemini_match IS NULL) as errors
            FROM cache_validation
        """))
        row = result.fetchone()
        print(f"\nDone! Total: {row[0]}, Confirmed: {row[1]}, Rejected: {row[2]}, Errors: {row[3]}", flush=True)

        # Show disagreements by sim bucket
        result = await session.execute(text("""
            SELECT
                CASE
                    WHEN trigram_sim >= 0.9 THEN '0.9+'
                    WHEN trigram_sim >= 0.7 THEN '0.7-0.9'
                    WHEN trigram_sim >= 0.5 THEN '0.5-0.7'
                END as bucket,
                COUNT(*) as total,
                COUNT(*) FILTER (WHERE gemini_match = true) as confirmed,
                COUNT(*) FILTER (WHERE gemini_match = false) as rejected
            FROM cache_validation
            GROUP BY 1 ORDER BY 1
        """))
        print("\nBy similarity bucket:")
        for row in result.fetchall():
            print(f"  {row[0]}: {row[1]} total, {row[2]} confirmed, {row[3]} rejected", flush=True)

    await engine.dispose()


if __name__ == "__main__":
    if not settings.gemini_api_key:
        print("Set GEMINI_API_KEY in .env")
        sys.exit(1)
    asyncio.run(run())
