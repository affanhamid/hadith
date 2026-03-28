"""Gemini Flash client for structured narrator extraction."""

import asyncio
import json

from google import genai

from hadith.config import settings

NARRATOR_EXTRACTION_PROMPT = """\
You are an expert in Islamic hadith sciences (ilm al-rijal). You are given a biography entry from Tahdhib al-Kamal by al-Mizzi.

Extract the following structured information from this entry. Return ONLY valid JSON, no markdown.

{
  "full_name_ar": "Full name in Arabic",
  "kunyah": "Kunyah (e.g. أبو هريرة) or null",
  "laqab": "Laqab/title or null",
  "nisbah": "Nisbah (e.g. المدني، القرشي) or null",
  "birth_year_ah": integer or null,
  "death_year_ah": integer or null,
  "birth_place": "Place name or null",
  "death_place": "Place name or null",
  "tabaqah": integer (1=sahabi, 2=tabi'i, etc.) or null,
  "gender": "male" or "female",
  "teachers": ["list of names this person narrated FROM (روى عن)"],
  "students": ["list of names who narrated FROM this person (روى عنه)"],
  "jarh_tadil": [
    {"scholar": "scholar name", "evaluation": "exact Arabic quote", "type": "jarh" or "tadil" or "mixed"}
  ],
  "aliases": ["alternative name forms used to refer to this person"],
  "bio_summary_ar": "Brief Arabic summary of the person (1-2 sentences)"
}

Important:
- For teachers/students, extract the names as they appear in the text
- For jarh_tadil, extract the actual evaluations by named scholars
- tabaqah: 1=Companion, 2=Senior Tabi'i, 3=Middle Tabi'i, etc. Estimate from context if not explicit
- If information is not present, use null for single values or empty lists for arrays
- The codes like (خ م د ت س ق) refer to which hadith books include this narrator: خ=Bukhari, م=Muslim, د=Abu Dawud, ت=Tirmidhi, س=Nasa'i, ق=Ibn Majah

Entry:
"""


async def extract_narrator(raw_text: str, client: genai.Client) -> dict | None:
    """Extract structured narrator data from a biography entry using Gemini."""
    try:
        response = await client.aio.models.generate_content(
            model=settings.gemini_model,
            contents=NARRATOR_EXTRACTION_PROMPT + raw_text,
            config=genai.types.GenerateContentConfig(
                temperature=0.1,
                max_output_tokens=65536,
                response_mime_type="application/json",
            ),
        )
        text = response.text.strip()
        # Strip markdown code fences if present
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
            text = text.rsplit("```", 1)[0]
        return json.loads(text)
    except json.JSONDecodeError as e:
        print(f"  JSON parse error: {e}")
        return None
    except Exception as e:
        print(f"  Error extracting narrator: {e}")
        return None


async def extract_batch(
    entries: list[tuple[int, str]],
    client: genai.Client,
    batch_size: int | None = None,
    delay: float | None = None,
) -> list[tuple[int, dict | None]]:
    """Extract narrators in batches with rate limiting.

    Args:
        entries: list of (index, raw_text) tuples
        client: Gemini client
        batch_size: concurrent requests per batch
        delay: seconds between batches
    """
    batch_size = batch_size or settings.gemini_batch_size
    delay = delay or settings.gemini_rate_limit_delay
    results = []

    for i in range(0, len(entries), batch_size):
        batch = entries[i : i + batch_size]
        tasks = [extract_narrator(text, client) for _, text in batch]
        batch_results = await asyncio.gather(*tasks)
        for (idx, _), result in zip(batch, batch_results):
            results.append((idx, result))
        if i + batch_size < len(entries):
            await asyncio.sleep(delay)

    return results
