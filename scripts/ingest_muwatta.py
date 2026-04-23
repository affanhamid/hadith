"""Ingest parsed Muwatta Malik JSON into PostgreSQL.

Reads data/muwatta/parsed/book_*.json produced by scrape_muwatta.py,
parses isnad chains from Arabic text, matches narrators via trigram
similarity (reusing narrator_name_cache), stores everything with
hadith_type=NULL (classified separately).
"""

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy import text

from hadith.db.models import Book, ChainNarrator, Hadith
from hadith.db.session import async_session, engine

PARSED_DIR = Path(__file__).parent.parent / "data" / "muwatta" / "parsed"

MUWATTA_AR = "موطأ مالك"
MUWATTA_EN = "Muwatta Malik"
MALIK_AUTHOR_AR = "مالك بن أنس"

DIACRITICS_RE = re.compile(r"[ً-ٰٟۖ-ۭ]")
TATWEEL_RE = re.compile(r"[ـ]")
ZWNJ_RE = re.compile(r"[​-‏‪-‮]")

# Yahya al-Laythi is the raawi of the recension — implicit when text says
# "وحدثني عن مالك" (without naming who "I" is).
YAHYA_ALLAYTHI = "يحيى بن يحيى الليثي"


def strip_diacritics(s: str) -> str:
    s = DIACRITICS_RE.sub("", s)
    s = TATWEEL_RE.sub("", s)
    s = ZWNJ_RE.sub("", s)
    return re.sub(r"\s+", " ", s).strip()


# Transmission patterns, tried in order. Each returns list of narrator names.
# "وحدثني عن مالك" → [yahya, malik]; "حدثني X" → [X]; "عن X" → [X]; etc.
def parse_chain_segment(seg: str) -> list[str]:
    seg = seg.strip().strip("،").strip()
    if not seg:
        return []

    # Strip leading connective و if followed by space
    if seg.startswith("و "):
        seg = seg[2:].strip()

    patterns = [
        # "وحدثني عن X" / "حدثني عن X" — implicit Yahya + named scholar
        (r"^و?حدثن[ياا]\s+عن\s+(.+)$", lambda m: [YAHYA_ALLAYTHI, m.group(1).strip()]),
        # "وحدثنا عن X" — same pattern
        (r"^و?أخبرن[ياا]\s+عن\s+(.+)$", lambda m: [YAHYA_ALLAYTHI, m.group(1).strip()]),
        # "حدثني X" / "حدثنا X"
        (r"^و?حدثن[ياا]\s+(.+)$", lambda m: [m.group(1).strip()]),
        (r"^و?أخبرن[ياا]\s+(.+)$", lambda m: [m.group(1).strip()]),
        # "عن X" / "عنِ X"
        (r"^عن\s+(.+)$", lambda m: [m.group(1).strip()]),
        # "سمعت X"
        (r"^سمعت\s+(.+)$", lambda m: [m.group(1).strip()]),
    ]
    for pat, fn in patterns:
        m = re.match(pat, seg)
        if m:
            name = fn(m)[0] if len(fn(m)) == 1 else None
            return fn(m)
    return []


YAHYA_BARE = "يحيى"


def extract_chain(text_ar: str) -> list[str]:
    """Walk isnad from start of text; stop at first non-transmission segment."""
    stripped = strip_diacritics(text_ar)
    # Strip leading punctuation/invisible chars that break parsing
    stripped = re.sub(r"^[\.‏\s]+", "", stripped)
    # Meta-framing "قال" at the start (Yahya's preface) — skip it
    stripped = re.sub(r"^قال\s+", "", stripped)

    # Some chains don't have a comma between مالك and أنه/سمع (e.g. balaghah).
    # Normalize by inserting a comma before أنه بلغه / أنه سمع when preceded by مالك.
    stripped = re.sub(r"(مالك)\s+(أنه\s+(?:بلغه|سمع))", r"\1،\2", stripped)

    segments = stripped.split("،")
    chain: list[str] = []
    for seg in segments:
        names = parse_chain_segment(seg)
        if not names:
            break
        for n in names:
            # Canonicalize bare "يحيى" at start → full name
            if not chain and n == YAHYA_BARE:
                n = YAHYA_ALLAYTHI
            if chain and chain[-1] == n:
                continue
            chain.append(n)
    return chain


async def match_narrator(session, name: str) -> tuple[int | None, float]:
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


async def load_all_parsed() -> list[dict]:
    out = []
    for p in sorted(PARSED_DIR.glob("book_*.json"), key=lambda x: int(x.stem.split("_")[1])):
        out.extend(json.loads(p.read_text()))
    return out


async def run(dry_run: bool = False, limit: int | None = None):
    hadiths = await load_all_parsed()
    print(f"Loaded {len(hadiths)} hadith entries from {PARSED_DIR}")
    if limit:
        hadiths = hadiths[:limit]

    async with async_session() as session:
        # Ensure Muwatta book exists
        existing = (await session.execute(
            text("SELECT id FROM books WHERE title_en = :en"), {"en": MUWATTA_EN}
        )).fetchone()
        if existing:
            book_id = existing[0]
            print(f"Muwatta book already exists (id={book_id})")
        else:
            b = Book(title_ar=MUWATTA_AR, title_en=MUWATTA_EN, author_name_ar=MALIK_AUTHOR_AR)
            session.add(b)
            await session.flush()
            book_id = b.id
            await session.commit()
            print(f"Created Muwatta book (id={book_id})")

        # Check if already ingested (via external_ref lookup)
        already = (await session.execute(
            text("SELECT COUNT(*) FROM hadiths WHERE book_id=:bid"), {"bid": book_id}
        )).scalar()
        if already:
            print(f"WARNING: {already} Muwatta hadiths already in DB; this run will add duplicates unless you clear them first.")

    # Load cache
    name_cache: dict[str, tuple[int | None, float]] = {}
    async with async_session() as session:
        result = await session.execute(text("SELECT raw_name, narrator_id, similarity_score FROM narrator_name_cache"))
        for row in result.fetchall():
            name_cache[row[0]] = (row[1], row[2] or 0.0)
        print(f"Loaded {len(name_cache)} cached name→narrator matches")

    # Collect unique names to match
    all_names = set()
    parsed_chains: list[list[str]] = []
    for h in hadiths:
        chain = extract_chain(h["text_ar"])
        parsed_chains.append(chain)
        all_names.update(chain)

    to_match = [n for n in all_names if n not in name_cache]
    print(f"Unique chain names: {len(all_names)} ({len(to_match)} new to match)")

    if dry_run:
        total_chain = sum(len(c) for c in parsed_chains)
        empty = sum(1 for c in parsed_chains if not c)
        print(f"DRY RUN — would ingest {len(hadiths)} hadith, {total_chain} chain links, {empty} with empty chain")
        print("\nSample chains:")
        for i in range(min(5, len(hadiths))):
            print(f"  {hadiths[i]['urn']} → {parsed_chains[i]}")
        await engine.dispose()
        return

    # Match unknown names
    async with async_session() as session:
        for i, name in enumerate(to_match):
            narrator_id, sim = await match_narrator(session, name)
            name_cache[name] = (narrator_id, sim)
            await session.execute(
                text("INSERT INTO narrator_name_cache (raw_name, narrator_id, similarity_score) VALUES (:name, :nid, :sim) ON CONFLICT (raw_name) DO NOTHING"),
                {"name": name, "nid": narrator_id, "sim": sim if narrator_id else None},
            )
            if (i + 1) % 50 == 0:
                await session.commit()
                print(f"  matched {i + 1}/{len(to_match)}", flush=True)
        await session.commit()

    matched = sum(1 for v in name_cache.values() if v[0] is not None)
    print(f"Match rate: {matched}/{len(name_cache)} ({matched * 100 / max(len(name_cache), 1):.1f}%)")

    # Insert hadiths + chains
    total_links = 0
    matched_links = 0
    for batch_start in range(0, len(hadiths), 200):
        batch = hadiths[batch_start:batch_start + 200]
        batch_chains = parsed_chains[batch_start:batch_start + 200]
        async with async_session() as session:
            for h, chain in zip(batch, batch_chains):
                hadith = Hadith(
                    book_id=book_id,
                    hadith_no=h.get("usc_ref", "") or h.get("arabic_ref", ""),
                    chapter_ar=h.get("book_ar", ""),
                    text_ar=h["text_ar"],
                    text_en=h.get("text_en") or None,
                    external_ref=f"sunnah.com/urn/{h['urn']}",
                    hadith_type=None,
                )
                session.add(hadith)
                await session.flush()

                # Chain: chain[0] is closest to Yahya (outermost), last is closest to Prophet
                # Convention from existing ingest: position 0 = closest to Prophet
                for pos, name in enumerate(reversed(chain)):
                    narrator_id, sim = name_cache.get(name, (None, 0.0))
                    session.add(ChainNarrator(
                        hadith_id=hadith.id,
                        narrator_id=narrator_id,
                        position=pos,
                        raw_name=name,
                        similarity_score=sim if narrator_id else None,
                    ))
                    total_links += 1
                    if narrator_id:
                        matched_links += 1

            await session.commit()
        print(f"  ingested {min(batch_start + 200, len(hadiths))}/{len(hadiths)}", flush=True)

    print(f"\nDone: {len(hadiths)} hadith ingested, {total_links} chain links ({matched_links} matched)")
    await engine.dispose()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true", help="Parse + preview, no DB writes")
    p.add_argument("--limit", type=int, help="Limit number of hadiths (for testing)")
    args = p.parse_args()
    asyncio.run(run(dry_run=args.dry_run, limit=args.limit))


if __name__ == "__main__":
    main()
