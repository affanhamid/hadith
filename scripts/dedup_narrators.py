"""Deduplicate narrator records.

Strict criteria (ALL must hold):
  - exact name match OR similarity(full_name_ar) >= 0.85
  - |death_year_ah_1 - death_year_ah_2| <= 2  (both must be non-null)
  - tabaqah equal (both non-null and equal)
  - no conflicting kunyah (both NULL, or equal, or one NULL)
  - no conflicting nisbah (same rule)

Union-find over pairs produces merge groups. Canonical per group chosen by:
  hadith_count DESC, then jarh_tadil count DESC, then raw_text length DESC, then id ASC.

Audit snapshot written to narrator_merges before each DELETE.

Usage:
  python scripts/dedup_narrators.py            # dry run: show sample
  python scripts/dedup_narrators.py --all      # dry run: show entire merge list
  python scripts/dedup_narrators.py --execute  # perform merge
"""

import argparse
import asyncio
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy import text

from hadith.db.session import async_session, engine

GENERIC_FIRST_NAMES = {"عطاء", "سفيان", "حماد", "يحيى", "محمد", "عبد الله", "أحمد", "علي"}


class UnionFind:
    def __init__(self):
        self.parent: dict[int, int] = {}

    def find(self, x: int) -> int:
        if x not in self.parent:
            self.parent[x] = x
            return x
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


async def build_candidate_pairs(s) -> list[dict]:
    """Find pairs passing strict dedup criteria."""
    result = await s.execute(text("""
        WITH hcount AS (
            SELECT narrator_id, COUNT(DISTINCT hadith_id) AS n
            FROM chain_narrators
            WHERE narrator_id IS NOT NULL
            GROUP BY narrator_id
        ),
        evalcount AS (
            SELECT narrator_id, COUNT(*) AS n FROM jarh_tadil GROUP BY narrator_id
        )
        SELECT
            n1.id AS id1, n1.full_name_ar AS name1, n1.kunyah AS k1, n1.nisbah AS ns1,
            n1.death_year_ah AS d1, n1.tabaqah AS t1,
            COALESCE(h1.n, 0) AS hc1, COALESCE(e1.n, 0) AS ec1,
            COALESCE(LENGTH(n1.raw_text), 0) AS rl1,
            n2.id AS id2, n2.full_name_ar AS name2, n2.kunyah AS k2, n2.nisbah AS ns2,
            n2.death_year_ah AS d2, n2.tabaqah AS t2,
            COALESCE(h2.n, 0) AS hc2, COALESCE(e2.n, 0) AS ec2,
            COALESCE(LENGTH(n2.raw_text), 0) AS rl2,
            similarity(n1.full_name_ar, n2.full_name_ar) AS sim
        FROM narrators n1
        JOIN narrators n2 ON n1.id < n2.id
        LEFT JOIN hcount h1 ON h1.narrator_id = n1.id
        LEFT JOIN hcount h2 ON h2.narrator_id = n2.id
        LEFT JOIN evalcount e1 ON e1.narrator_id = n1.id
        LEFT JOIN evalcount e2 ON e2.narrator_id = n2.id
        WHERE
            n1.death_year_ah IS NOT NULL AND n2.death_year_ah IS NOT NULL
            AND ABS(n1.death_year_ah - n2.death_year_ah) <= 2
            AND n1.tabaqah IS NOT NULL AND n2.tabaqah IS NOT NULL
            AND n1.tabaqah = n2.tabaqah
            -- exact name match only; similarity-based matching produced false positives
            -- (e.g. "عبد الله بن محمد" matching "محمد بن عبد الله بن محمد")
            AND n1.full_name_ar = n2.full_name_ar
            AND (n1.kunyah IS NULL OR n2.kunyah IS NULL OR n1.kunyah = n2.kunyah)
            -- nisbah intentionally not required to match; Gemini extraction produced
            -- different valid nisbahs for the same person (e.g. Zuhri: "الزهري" vs "القرشي، المدني")
    """))
    return [dict(r._mapping) for r in result.fetchall()]


def build_groups(pairs: list[dict]) -> dict[int, dict]:
    """Union-find → groups. Return {root_id: {members: [info], canonical_id: int}}."""
    uf = UnionFind()
    member_info: dict[int, dict] = {}
    for p in pairs:
        uf.union(p["id1"], p["id2"])
        for side in (1, 2):
            nid = p[f"id{side}"]
            if nid not in member_info:
                member_info[nid] = {
                    "id": nid,
                    "name": p[f"name{side}"],
                    "kunyah": p[f"k{side}"],
                    "nisbah": p[f"ns{side}"],
                    "death": p[f"d{side}"],
                    "tabaqah": p[f"t{side}"],
                    "hadith_count": p[f"hc{side}"],
                    "eval_count": p[f"ec{side}"],
                    "raw_len": p[f"rl{side}"],
                }

    groups: dict[int, dict] = defaultdict(lambda: {"members": [], "max_sim": 0.0})
    for p in pairs:
        root = uf.find(p["id1"])
        groups[root]["max_sim"] = max(groups[root]["max_sim"], float(p["sim"] or 0))

    for nid, info in member_info.items():
        root = uf.find(nid)
        # add uniquely
        if not any(m["id"] == nid for m in groups[root]["members"]):
            groups[root]["members"].append(info)

    # Pick canonical: hadith_count DESC, then raw_text length (bio completeness),
    # then eval_count, then lowest id
    for root, g in groups.items():
        g["canonical"] = max(
            g["members"],
            key=lambda m: (m["hadith_count"], m["raw_len"], m["eval_count"], -m["id"]),
        )
        g["merged_ids"] = [m["id"] for m in g["members"] if m["id"] != g["canonical"]["id"]]
    return groups


def print_group(g: dict):
    c = g["canonical"]
    print(f"\n  CANONICAL  id={c['id']:5d}  hc={c['hadith_count']:4d}  ec={c['eval_count']:3d}  bio={c['raw_len']:5d}  t={c['tabaqah']}  d={c['death']}")
    print(f"             name: {c['name'][:80]}")
    print(f"             kun={c['kunyah']}  nis={c['nisbah']}")
    for m in g["members"]:
        if m["id"] == c["id"]:
            continue
        print(f"  merge      id={m['id']:5d}  hc={m['hadith_count']:4d}  ec={m['eval_count']:3d}  bio={m['raw_len']:5d}  t={m['tabaqah']}  d={m['death']}")
        print(f"             name: {m['name'][:80]}")
        print(f"             kun={m['kunyah']}  nis={m['nisbah']}")
    print(f"  (max similarity in group: {g['max_sim']:.2f})")


def biased_sample(groups: dict, n: int = 30) -> list:
    """Prioritize risky pairs: generic first name, large hadith_count, non-zero death diff."""
    gs = list(groups.values())
    must_review: list = []
    ordinary: list = []
    for g in gs:
        names = [m["name"] for m in g["members"]]
        first_name_tokens = [name.split()[0] if name else "" for name in names]
        generic = any(fn in GENERIC_FIRST_NAMES for fn in first_name_tokens)
        big = any(m["hadith_count"] >= 500 for m in g["members"])
        deaths = {m["death"] for m in g["members"] if m["death"] is not None}
        death_diff = (max(deaths) - min(deaths)) if len(deaths) >= 2 else 0

        if generic or big or death_diff > 0:
            must_review.append(g)
        else:
            ordinary.append(g)

    random.seed(42)
    random.shuffle(must_review)
    random.shuffle(ordinary)
    return (must_review + ordinary)[:n]


async def execute_merges(s, groups: dict):
    """Perform the actual merges inside a single transaction."""
    print("\nExecuting merges...")
    for root, g in groups.items():
        canonical_id = g["canonical"]["id"]
        for merged in g["members"]:
            mid = merged["id"]
            if mid == canonical_id:
                continue

            # Snapshot the row
            row = (await s.execute(
                text("SELECT row_to_json(n.*)::jsonb AS snap FROM narrators n WHERE id = :id"),
                {"id": mid},
            )).scalar()

            await s.execute(text("""
                INSERT INTO narrator_merges (canonical_id, merged_id, similarity_score, merged_data)
                VALUES (:cid, :mid, :sim, :snap)
            """), {"cid": canonical_id, "mid": mid, "sim": g["max_sim"], "snap": json.dumps(row)})

            # Rewrite FKs
            await s.execute(text("UPDATE chain_narrators SET narrator_id = :c WHERE narrator_id = :m"), {"c": canonical_id, "m": mid})
            await s.execute(text("UPDATE jarh_tadil SET narrator_id = :c WHERE narrator_id = :m"), {"c": canonical_id, "m": mid})
            await s.execute(text("UPDATE narrator_aliases SET narrator_id = :c WHERE narrator_id = :m"), {"c": canonical_id, "m": mid})
            await s.execute(text("UPDATE narrator_teachers SET narrator_id = :c WHERE narrator_id = :m"), {"c": canonical_id, "m": mid})
            await s.execute(text("UPDATE narrator_teachers SET teacher_narrator_id = :c WHERE teacher_narrator_id = :m"), {"c": canonical_id, "m": mid})
            await s.execute(text("UPDATE narrator_students SET narrator_id = :c WHERE narrator_id = :m"), {"c": canonical_id, "m": mid})
            await s.execute(text("UPDATE narrator_students SET student_narrator_id = :c WHERE student_narrator_id = :m"), {"c": canonical_id, "m": mid})

            # name_cache has unique(raw_name); delete dupe rows first then re-point
            await s.execute(text("""
                DELETE FROM narrator_name_cache
                WHERE narrator_id = :m AND raw_name IN (SELECT raw_name FROM narrator_name_cache WHERE narrator_id = :c)
            """), {"c": canonical_id, "m": mid})
            await s.execute(text("UPDATE narrator_name_cache SET narrator_id = :c WHERE narrator_id = :m"), {"c": canonical_id, "m": mid})

            # Delete the merged narrator
            await s.execute(text("DELETE FROM narrators WHERE id = :m"), {"m": mid})

    await s.commit()


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("--execute", action="store_true", help="Actually perform merges")
    p.add_argument("--all", action="store_true", help="Print full list instead of 30 samples")
    args = p.parse_args()

    async with async_session() as s:
        pairs = await build_candidate_pairs(s)
        print(f"Candidate pairs: {len(pairs)}")

        groups = build_groups(pairs)
        total_merges = sum(len(g["merged_ids"]) for g in groups.values())
        print(f"Groups: {len(groups)}  ({total_merges} narrators will be deleted)\n")

        # Size histogram
        size_hist: dict[int, int] = defaultdict(int)
        for g in groups.values():
            size_hist[len(g["members"])] += 1
        for size in sorted(size_hist):
            print(f"  groups of size {size}: {size_hist[size]}")

        # Sample to review
        print("\n=== Review sample (biased toward risky cases) ===")
        samples = list(groups.values()) if args.all else biased_sample(groups, 30)
        for g in samples:
            print_group(g)

        if not args.execute:
            print(f"\nDry run. Re-run with --execute to perform {total_merges} merges.")
            await engine.dispose()
            return

        await execute_merges(s, groups)
        remaining = (await s.execute(text("SELECT COUNT(*) FROM narrators"))).scalar()
        audit_n = (await s.execute(text("SELECT COUNT(*) FROM narrator_merges"))).scalar()
        print(f"\nMerge complete.  narrators now: {remaining}  audit rows: {audit_n}")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
