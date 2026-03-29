"""Ingest hadith from Sanadset and link narrator chains via trigram matching."""

import argparse
import asyncio
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy import text

from hadith.db.models import Book, ChainNarrator, Hadith
from hadith.db.session import async_session, engine

BOOKS = {
    "Sahih Bukhari": "صحيح البخاري",
    "Sahih Muslim": "صحيح مسلم",
    "Sunan Abi Da'ud": "سنن أبي داود",
    "Jami' al-Tirmidhi": "جامع الترمذي",
    "Sunan an-Nasa'i": "سنن النسائي",
    "Sunan Ibn Majah": "سنن ابن ماجه",
}


def extract_ar(name: str) -> str:
    """Extract Arabic name from Sanadset format."""
    ar = re.search(r"[\u0600-\u06FF][^\)]*", name)
    if ar:
        txt = ar.group(0).strip()
        txt = re.sub(r"\s*\(?\s*رضي الله عنه.*", "", txt)
        return txt.strip()
    return ""


def load_rawis(path: str) -> dict[str, str]:
    """Load Sanadset narrator index → Arabic name mapping."""
    mapping = {}
    with open(path, "r") as f:
        for row in csv.DictReader(f):
            idx = row["scholar_indx"].strip()
            ar = extract_ar(row["name"])
            if ar:
                mapping[idx] = ar
    return mapping


async def match_narrator(session, name: str) -> tuple[int | None, float]:
    """Find best matching narrator in our DB via trigram similarity."""
    result = await session.execute(
        text("""
            (SELECT id, full_name_ar, similarity(full_name_ar, :name) as sim FROM narrators WHERE full_name_ar % :name ORDER BY sim DESC LIMIT 1)
            UNION ALL
            (SELECT n.id, n.full_name_ar, similarity(na.alias_ar, :name) as sim FROM narrator_aliases na JOIN narrators n ON n.id=na.narrator_id WHERE na.alias_ar % :name ORDER BY sim DESC LIMIT 1)
            ORDER BY sim DESC LIMIT 1
        """),
        {"name": name},
    )
    row = result.fetchone()
    if row and row[2] >= 0.4:
        return row[0], row[2]
    return None, 0.0


async def run(hadith_path: str, rawis_path: str, test: bool = False):
    print("Loading Sanadset narrator mapping...")
    rawi_map = load_rawis(rawis_path)
    print(f"  {len(rawi_map)} narrators loaded")

    print("Loading hadith...")
    hadiths = []
    with open(hadith_path, "r") as f:
        for row in csv.DictReader(f):
            hadiths.append(row)
    print(f"  {len(hadiths)} hadith loaded")

    if test:
        hadiths = hadiths[:20]
        print(f"  Test mode: processing {len(hadiths)} hadith")

    # Create books
    async with async_session() as session:
        for en, ar in BOOKS.items():
            existing = await session.execute(
                text("SELECT id FROM books WHERE title_en = :en"), {"en": en}
            )
            if not existing.fetchone():
                session.add(Book(title_ar=ar, title_en=en))
        await session.commit()

        # Get book ID mapping
        result = await session.execute(text("SELECT id, title_en FROM books"))
        book_map = {row[1]: row[0] for row in result.fetchall()}

    # Build narrator match cache (persistent in DB)
    print("Building narrator match cache...", flush=True)
    name_cache: dict[str, tuple[int | None, float]] = {}

    async with async_session() as session:
        # Load existing cache from DB
        result = await session.execute(text("SELECT raw_name, narrator_id, similarity_score FROM narrator_name_cache"))
        for row in result.fetchall():
            name_cache[row[0]] = (row[1], row[2] or 0.0)
        print(f"  Loaded {len(name_cache)} cached matches from DB", flush=True)

        # Find unique names we still need to match
        unique_ids = set()
        for h in hadiths:
            for idx in h["chain_indx"].split(","):
                unique_ids.add(idx.strip())

        unique_names = {idx: rawi_map.get(idx, "") for idx in unique_ids}
        unique_names = {idx: name for idx, name in unique_names.items() if name}
        to_match = {idx: name for idx, name in unique_names.items() if name not in name_cache}
        print(f"  {len(unique_names)} unique names, {len(to_match)} need matching", flush=True)

        done = 0
        for idx, name in to_match.items():
            narrator_id, sim = await match_narrator(session, name)
            name_cache[name] = (narrator_id, sim)
            # Persist to DB
            await session.execute(
                text("INSERT INTO narrator_name_cache (raw_name, narrator_id, similarity_score) VALUES (:name, :nid, :sim) ON CONFLICT (raw_name) DO NOTHING"),
                {"name": name, "nid": narrator_id, "sim": sim if narrator_id else None},
            )
            done += 1
            if done % 100 == 0:
                await session.commit()
                print(f"    Matched {done}/{len(to_match)}...", flush=True)
        await session.commit()

    matched = sum(1 for v in name_cache.values() if v[0] is not None)
    print(f"  Cache built: {matched}/{len(name_cache)} names matched ({matched * 100 / max(len(name_cache), 1):.1f}%)", flush=True)

    # Ingest hadith
    print("Ingesting hadith...")
    total = 0
    chain_links = 0
    matched_links = 0

    for batch_start in range(0, len(hadiths), 500):
        batch = hadiths[batch_start: batch_start + 500]
        async with async_session() as session:
            for h in batch:
                source = h["source"].strip()
                book_id = book_map.get(source)
                if not book_id:
                    continue

                hadith = Hadith(
                    book_id=book_id,
                    hadith_no=h["hadith_no"].strip(),
                    chapter_ar=h["chapter"].strip(),
                    text_ar=h["text_ar"],
                    text_en=h.get("text_en", ""),
                    sanadset_id=int(h["id"]),
                )
                session.add(hadith)
                await session.flush()

                # Add chain narrators
                chain_ids = [idx.strip() for idx in h["chain_indx"].split(",")]
                for pos, idx in enumerate(reversed(chain_ids)):  # reverse: Prophet end = 0
                    raw_name = rawi_map.get(idx, "")
                    narrator_id, sim = name_cache.get(raw_name, (None, 0.0))

                    session.add(ChainNarrator(
                        hadith_id=hadith.id,
                        narrator_id=narrator_id,
                        position=pos,
                        raw_name=raw_name,
                        similarity_score=sim if narrator_id else None,
                    ))
                    chain_links += 1
                    if narrator_id:
                        matched_links += 1

                total += 1

            await session.commit()
        print(f"  {min(batch_start + 500, len(hadiths))}/{len(hadiths)} hadith ingested", flush=True)

    print(f"\nDone!")
    print(f"  Hadith: {total}")
    print(f"  Chain links: {chain_links} ({matched_links} matched, {chain_links - matched_links} unmatched)")

    await engine.dispose()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hadith", default="data/sanadset/all_hadiths_clean.csv")
    parser.add_argument("--rawis", default="data/sanadset/all_rawis.csv")
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(args.hadith, args.rawis, test=args.test))


if __name__ == "__main__":
    main()
