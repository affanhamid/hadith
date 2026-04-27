"""Translate Sunan ad-Darimi hadiths to English using Gemini Flash.

sunnah.com doesn't provide English for Darimi (unlike Sittah and Muwatta).
This script fills text_en with machine translations, labeled as such.
"""

import argparse
import asyncio
import sys
from pathlib import Path

from google import genai
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from hadith.config import settings
from hadith.db.session import async_session, engine

DARIMI_BOOK_ID = 14
CONCURRENCY = 10
COMMIT_EVERY = 100

PROMPT = """You are translating a hadith from Sunan ad-Darimi into English.

Translate naturally in the style of published hadith translations (e.g. sunnah.com).

Rules:
- Translate the entire hadith INCLUDING the isnad (chain of narrators), using conventional English forms (e.g. "X reported from Y from Z that the Messenger of Allah (ﷺ) said: ...").
- Use (ﷺ) after the Prophet's name to denote "peace and blessings of Allah be upon him".
- Use "(may Allah be pleased with him/her)" after Companion names when natural.
- Preserve Quranic verse quotations in {{curly braces}}.
- Output ONLY the English translation. No preamble, no markdown, no commentary.

Arabic:
{arabic}
"""


async def translate_one(client: genai.Client, text_ar: str) -> str | None:
    try:
        response = await client.aio.models.generate_content(
            model=settings.gemini_model,
            contents=PROMPT.format(arabic=text_ar),
            config=genai.types.GenerateContentConfig(
                temperature=0.2,
                max_output_tokens=4096,
            ),
        )
        out = (response.text or "").strip()
        if out.startswith("```"):
            out = out.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        return out or None
    except Exception as e:
        print(f"  translation error: {e}", flush=True)
        return None


async def main(limit: int | None = None):
    if not settings.gemini_api_key:
        print("GEMINI_API_KEY not set", file=sys.stderr)
        sys.exit(1)

    client = genai.Client(api_key=settings.gemini_api_key)

    async with async_session() as s:
        rows = (await s.execute(text("""
            SELECT id, text_ar FROM hadiths
            WHERE book_id = :bid AND (text_en IS NULL OR text_en = '')
            ORDER BY id
        """), {"bid": DARIMI_BOOK_ID})).fetchall()

    if limit:
        rows = rows[:limit]
    print(f"Translating {len(rows)} Darimi hadiths (concurrency={CONCURRENCY})...", flush=True)

    sem = asyncio.Semaphore(CONCURRENCY)

    async def task(hid: int, text_ar: str):
        async with sem:
            return hid, await translate_one(client, text_ar)

    done = 0
    failed = 0
    for batch_start in range(0, len(rows), COMMIT_EVERY):
        batch = rows[batch_start: batch_start + COMMIT_EVERY]
        results = await asyncio.gather(*[task(r[0], r[1]) for r in batch])

        async with async_session() as s:
            for hid, translation in results:
                if translation:
                    await s.execute(
                        text("UPDATE hadiths SET text_en = :t WHERE id = :id"),
                        {"t": translation, "id": hid},
                    )
            await s.commit()

        done += len(batch)
        batch_failed = sum(1 for _, t in results if not t)
        failed += batch_failed
        print(f"  {done}/{len(rows)}  ({batch_failed} failed in batch)", flush=True)

    print(f"\nDone: {done - failed} translated, {failed} failed.")
    await engine.dispose()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, help="Limit for testing")
    args = p.parse_args()
    asyncio.run(main(limit=args.limit))
