"""Rollback chain refixes by restoring chain_narrators from audit snapshots."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy import text

from hadith.db.session import async_session, engine


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("--book", help="rollback only refixes for hadiths in this book")
    p.add_argument("--all", action="store_true", help="rollback ALL refixes")
    p.add_argument("--execute", action="store_true")
    args = p.parse_args()

    if not (args.book or args.all):
        p.error("supply --book or --all")

    async with async_session() as s:
        if args.book:
            rows = (await s.execute(text("""
                SELECT cr.id, cr.hadith_id, cr.old_chain
                FROM chain_refixes cr JOIN hadiths h ON h.id = cr.hadith_id
                JOIN books b ON b.id = h.book_id
                WHERE b.title_en = :b
            """), {"b": args.book})).fetchall()
        else:
            rows = (await s.execute(text("SELECT id, hadith_id, old_chain FROM chain_refixes"))).fetchall()

        print(f"Rollback candidates: {len(rows)} (mode: {'EXECUTE' if args.execute else 'DRY RUN'})")
        if not args.execute:
            await engine.dispose()
            return

        for refix_id, hid, old_chain_json in rows:
            old = old_chain_json if isinstance(old_chain_json, list) else json.loads(old_chain_json)
            await s.execute(text("DELETE FROM chain_narrators WHERE hadith_id = :h"), {"h": hid})
            for cn in old:
                await s.execute(text("""
                    INSERT INTO chain_narrators (hadith_id, narrator_id, position, raw_name, similarity_score)
                    VALUES (:h, :nid, :pos, :name, :sim)
                """), {
                    "h": hid, "nid": cn["narrator_id"], "pos": cn["position"],
                    "name": cn["raw_name"],
                    "sim": cn.get("similarity") or cn.get("similarity_score"),
                })
            await s.execute(text("DELETE FROM chain_refixes WHERE id = :i"), {"i": refix_id})

        await s.commit()
        print(f"Restored {len(rows)} chains.")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
