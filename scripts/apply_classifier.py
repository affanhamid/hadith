"""Run the heuristic classifier over all Muwatta hadiths and write hadith_type.

Reuses the classify/has_prophet_action/sahabi_in_text logic from classify_test.py.
"""

import asyncio
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent))

from sqlalchemy import text

from classify_test import classify  # noqa: E402
from hadith.db.session import async_session, engine  # noqa: E402

# Books to classify; Muwatta (13) and Darimi (14) for now. Sittah classifier would need
# different heuristics (balagh/fatwa rarely apply) so not included here.
BOOK_IDS = [13, 14]


async def main():
    async with async_session() as s:
        result = await s.execute(text("""
            SELECT h.id, h.text_ar, cn.position, cn.raw_name, n.tabaqah
            FROM hadiths h
            LEFT JOIN chain_narrators cn ON cn.hadith_id = h.id
            LEFT JOIN narrators n ON n.id = cn.narrator_id
            WHERE h.book_id = ANY(:bids) AND h.hadith_type IS NULL
            ORDER BY h.id, cn.position
        """), {"bids": BOOK_IDS})
        rows = result.fetchall()

    hadiths: dict[int, dict] = {}
    for hid, text_ar, pos, raw_name, tab in rows:
        if hid not in hadiths:
            hadiths[hid] = {"text_ar": text_ar, "chain": []}
        if pos is not None:
            hadiths[hid]["chain"].append((pos, raw_name or "", tab))

    results = {}
    for hid, h in hadiths.items():
        results[hid] = classify(h["text_ar"], h["chain"])

    counts = Counter(results.values())
    print(f"Classified {len(results)} Muwatta hadiths:")
    for k, v in sorted(counts.items(), key=lambda x: -x[1]):
        label = k if k else "(unclassified)"
        print(f"  {label:15s} {v:5d}  ({v*100/len(results):.1f}%)")

    # Write to DB
    print("\nWriting to DB...")
    async with async_session() as s:
        for hid, t in results.items():
            await s.execute(
                text("UPDATE hadiths SET hadith_type = :t WHERE id = :id"),
                {"t": t, "id": hid},
            )
        await s.commit()
    print("Done.")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
