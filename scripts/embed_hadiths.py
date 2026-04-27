"""Generate Gemini embeddings for all hadiths and store in the embedding column.

Uses gemini-embedding-001 with output_dimensionality=768 for storage efficiency.
Embeds the concatenation of English + Arabic so semantic search works for queries
in either language.

Resumable: skips hadiths that already have an embedding.
"""

import argparse
import asyncio
import sys
from pathlib import Path

from google import genai
from google.genai import types
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from hadith.config import settings
from hadith.db.session import async_session, engine

EMBED_MODEL = "gemini-embedding-001"
EMBED_DIM = 768
CONCURRENCY = 8
COMMIT_EVERY = 200


def build_input(text_en: str | None, text_ar: str) -> str:
    """Concat English (if any) + Arabic for multilingual embedding."""
    parts = []
    if text_en:
        parts.append(text_en.strip())
    parts.append(text_ar.strip())
    return "\n".join(parts)[:8000]  # safety cap


async def embed_one(client: genai.Client, content: str) -> list[float] | None:
    try:
        resp = await client.aio.models.embed_content(
            model=EMBED_MODEL,
            contents=content,
            config=types.EmbedContentConfig(
                output_dimensionality=EMBED_DIM,
                task_type="RETRIEVAL_DOCUMENT",
            ),
        )
        return list(resp.embeddings[0].values)
    except Exception as e:
        print(f"  embed error: {e}", flush=True)
        return None


def to_pgvector(vec: list[float]) -> str:
    """pgvector text format: '[1.0,2.0,...]'"""
    return "[" + ",".join(f"{v:.7f}" for v in vec) + "]"


async def main(limit: int | None = None):
    if not settings.gemini_api_key:
        print("GEMINI_API_KEY not set", file=sys.stderr)
        sys.exit(1)

    client = genai.Client(api_key=settings.gemini_api_key)

    async with async_session() as s:
        rows = (await s.execute(text("""
            SELECT id, text_en, text_ar FROM hadiths
            WHERE embedding IS NULL
            ORDER BY id
        """))).fetchall()

    if limit:
        rows = rows[:limit]
    print(f"Embedding {len(rows)} hadiths (model={EMBED_MODEL}, dim={EMBED_DIM}, concurrency={CONCURRENCY})...", flush=True)

    sem = asyncio.Semaphore(CONCURRENCY)

    async def task(hid: int, text_en: str | None, text_ar: str):
        async with sem:
            content = build_input(text_en, text_ar)
            return hid, await embed_one(client, content)

    done = 0
    failed = 0
    for batch_start in range(0, len(rows), COMMIT_EVERY):
        batch = rows[batch_start: batch_start + COMMIT_EVERY]
        results = await asyncio.gather(*[task(r[0], r[1], r[2]) for r in batch])

        async with async_session() as s:
            for hid, vec in results:
                if vec is None:
                    continue
                await s.execute(
                    text("UPDATE hadiths SET embedding = :v WHERE id = :id"),
                    {"v": to_pgvector(vec), "id": hid},
                )
            await s.commit()

        done += len(batch)
        batch_failed = sum(1 for _, v in results if v is None)
        failed += batch_failed
        print(f"  {done}/{len(rows)}  ({batch_failed} failed in batch)", flush=True)

    print(f"\nDone: {done - failed} embedded, {failed} failed.")
    await engine.dispose()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, help="Limit for testing")
    args = p.parse_args()
    asyncio.run(main(limit=args.limit))
