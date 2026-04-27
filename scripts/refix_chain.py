"""Re-extract a hadith's isnad chain from its `text_ar` and replace the stored chain.

Useful when chain_narrators came from a different source (e.g. Sanadset) and
diverges from the actual Arabic text isnad displayed to users.

Usage:
  python scripts/refix_chain.py AD.26.9                  # single hadith by slug
  python scripts/refix_chain.py 12345                    # by id
  python scripts/refix_chain.py --book "Sahih Bukhari"   # all hadiths in a book
  python scripts/refix_chain.py --all-mismatches         # all where stored != parsed length

Default mode is dry-run (shows diff). Add --execute to apply.
Every change is snapshotted to chain_refixes for rollback.
"""

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy import text

from hadith.db.session import async_session, engine

DIACRITICS_RE = re.compile(r"[ً-ٰٟۖ-ۭ]")
TATWEEL_RE = re.compile(r"[ـ]")


def strip_d(s: str) -> str:
    s = DIACRITICS_RE.sub("", s)
    s = TATWEEL_RE.sub("", s)
    return re.sub(r"\s+", " ", s).strip()


def parse_chain_segment(seg: str) -> list[str]:
    """Standard isnad segment patterns. Returns 0+ narrator names."""
    seg = seg.strip().strip("،").strip()
    if not seg:
        return []
    if seg.startswith("و "):
        seg = seg[2:].strip()
    elif seg.startswith("ف "):
        seg = seg[2:].strip()
    seg = re.sub(r"^قال\s*:?\s*", "", seg)

    patterns = [
        (r"^(?:أخبرن[ياا]|حدثن[ياا]|أنبأن[ياا])\s+(.+)$", lambda m: [m.group(1).strip()]),
        (r"^عن\s+(.+)$", lambda m: [m.group(1).strip()]),
        (r"^سمعت\s+(.+)$", lambda m: [m.group(1).strip()]),
    ]
    for pat, fn in patterns:
        m = re.match(pat, seg)
        if m:
            return fn(m)
    return []


def extract_chain(text_ar: str) -> list[str]:
    """Walk the isnad from the start of text; stop at first non-transmission segment."""
    stripped = strip_d(text_ar)
    stripped = re.sub(r"^[\.‏\s]+", "", stripped)
    # normalize " قال : " to "، " for chain parsing
    stripped = re.sub(r"\s+قال\s*:\s*", "، ", stripped)

    segments = stripped.split("،")
    chain: list[str] = []
    for seg in segments:
        names = parse_chain_segment(seg)
        if not names:
            break
        for n in names:
            if chain and chain[-1] == n:
                continue
            chain.append(n)
    return chain


async def match_narrator(s, name: str, cache: dict) -> tuple[int | None, float]:
    if name in cache:
        return cache[name]
    result = await s.execute(
        text("""
            (SELECT id, similarity(full_name_ar, :n) AS sim FROM narrators
             WHERE full_name_ar % :n ORDER BY sim DESC LIMIT 1)
            UNION ALL
            (SELECT n.id, similarity(na.alias_ar, :n) AS sim FROM narrator_aliases na
             JOIN narrators n ON n.id = na.narrator_id
             WHERE na.alias_ar % :n ORDER BY sim DESC LIMIT 1)
            ORDER BY sim DESC LIMIT 1
        """),
        {"n": name},
    )
    row = result.fetchone()
    if row and row[1] and row[1] >= 0.4:
        cache[name] = (row[0], float(row[1]))
    else:
        cache[name] = (None, 0.0)
    return cache[name]


async def get_old_chain(s, hadith_id: int) -> list[dict]:
    rows = (await s.execute(text("""
        SELECT position, raw_name, narrator_id, similarity_score
        FROM chain_narrators WHERE hadith_id = :h ORDER BY position
    """), {"h": hadith_id})).fetchall()
    return [{"position": r[0], "raw_name": r[1], "narrator_id": r[2], "similarity": r[3]} for r in rows]


def diff_chains(old: list[dict], new: list[dict]) -> str:
    out = []
    out.append("  OLD chain                                                NEW chain")
    out.append("  " + "-" * 50 + "  " + "-" * 50)
    n = max(len(old), len(new))
    for i in range(n):
        o = old[i] if i < len(old) else None
        nw = new[i] if i < len(new) else None
        ol = (o["raw_name"] or "?")[:48] + (f" (id={o['narrator_id']})" if o and o["narrator_id"] else "") if o else "—"
        nl = (nw["raw_name"] or "?")[:48] + (f" (id={nw['narrator_id']})" if nw and nw["narrator_id"] else "") if nw else "—"
        marker = "  " if (o and nw and o["raw_name"] == nw["raw_name"]) else "≠ "
        out.append(f"  {marker}[{i}] {ol:<55} {nl}")
    return "\n".join(out)


async def refix(s, h: dict, cache: dict, execute: bool) -> bool:
    """Returns True if changes were made."""
    new_names = extract_chain(h["text_ar"])
    old_chain = await get_old_chain(s, h["id"])

    # Build new chain rows: position 0 = closest to Prophet (last in narrator order)
    new_chain = []
    for pos, name in enumerate(reversed(new_names)):
        nid, sim = await match_narrator(s, name, cache)
        new_chain.append({"position": pos, "raw_name": name, "narrator_id": nid, "similarity": sim})

    # Compare by raw_name set (ordered)
    old_names = [c["raw_name"] for c in sorted(old_chain, key=lambda c: c["position"])]
    new_names_ordered = [c["raw_name"] for c in new_chain]
    if old_names == new_names_ordered:
        print(f"  {h.get('slug') or h['id']}: no change")
        return False

    print(f"\n=== {h.get('slug') or h['id']} ===")
    print(f"  text: {h['text_ar'][:200]}...")
    print(diff_chains(old_chain, new_chain))

    if not execute:
        return True

    # Snapshot
    await s.execute(text("""
        INSERT INTO chain_refixes (hadith_id, old_chain, new_chain) VALUES (:h, :o, :n)
    """), {"h": h["id"], "o": json.dumps(old_chain), "n": json.dumps(new_chain)})
    # Delete old, insert new
    await s.execute(text("DELETE FROM chain_narrators WHERE hadith_id = :h"), {"h": h["id"]})
    for cn in new_chain:
        await s.execute(text("""
            INSERT INTO chain_narrators (hadith_id, narrator_id, position, raw_name, similarity_score)
            VALUES (:h, :nid, :pos, :name, :sim)
        """), {"h": h["id"], "nid": cn["narrator_id"], "pos": cn["position"], "name": cn["raw_name"], "sim": cn["similarity"] if cn["narrator_id"] else None})
    return True


async def find_targets(s, args) -> list[dict]:
    if args.target:
        # slug or id
        target = args.target
        if target.isdigit():
            sql = "SELECT id, slug, text_ar FROM hadiths WHERE id = :t"
        else:
            sql = "SELECT id, slug, text_ar FROM hadiths WHERE slug = :t"
        row = (await s.execute(text(sql), {"t": int(target) if target.isdigit() else target})).fetchone()
        return [{"id": row[0], "slug": row[1], "text_ar": row[2]}] if row else []

    if args.book:
        rows = (await s.execute(text("""
            SELECT h.id, h.slug, h.text_ar FROM hadiths h JOIN books b ON b.id = h.book_id
            WHERE b.title_en = :b ORDER BY h.id
        """), {"b": args.book})).fetchall()
        return [{"id": r[0], "slug": r[1], "text_ar": r[2]} for r in rows]

    if args.all_mismatches:
        # find hadiths where stored chain length != length parsed from text_ar
        # this is approximate but useful as a filter
        rows = (await s.execute(text("""
            SELECT h.id, h.slug, h.text_ar, COUNT(cn.id) AS chain_len
            FROM hadiths h LEFT JOIN chain_narrators cn ON cn.hadith_id = h.id
            GROUP BY h.id, h.slug, h.text_ar
        """))).fetchall()
        return [{"id": r[0], "slug": r[1], "text_ar": r[2]} for r in rows]

    return []


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("target", nargs="?", help="hadith slug (e.g. AD.26.9) or id")
    p.add_argument("--book", help="apply to all hadiths in a book")
    p.add_argument("--all-mismatches", action="store_true", help="check all hadiths")
    p.add_argument("--execute", action="store_true", help="actually apply changes")
    p.add_argument("--limit", type=int)
    args = p.parse_args()

    if not (args.target or args.book or args.all_mismatches):
        p.error("supply a slug/id, --book, or --all-mismatches")

    async with async_session() as s:
        targets = await find_targets(s, args)
        if args.limit:
            targets = targets[:args.limit]
        print(f"Targets: {len(targets)}  (mode: {'EXECUTE' if args.execute else 'DRY RUN'})")

        cache: dict = {}
        changed = 0
        for h in targets:
            if await refix(s, h, cache, args.execute):
                changed += 1
        if args.execute:
            await s.commit()

        print(f"\n{changed}/{len(targets)} hadiths {'updated' if args.execute else 'would change'}")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
