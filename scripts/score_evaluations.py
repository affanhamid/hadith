"""Classify each jarh_tadil row into one of 10 classical ranks, then write
an aggregate reliability_score (0-1) to each narrator.

Rank mapping follows the standard Ibn Hajar marātib scale, adjusted to 10 ranks.
Higher-priority (more specific / negation-bearing) patterns match first so that
phrases like "ليس بثقة" classify as da'if, not thiqa.
"""

import asyncio
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy import text

from hadith.db.session import async_session, engine

DIACRITICS_RE = re.compile(r"[ً-ٰٟۖ-ۭ]")
TATWEEL_RE = re.compile(r"[ـ]")


def strip(s: str) -> str:
    s = DIACRITICS_RE.sub("", s)
    s = TATWEEL_RE.sub("", s)
    return re.sub(r"\s+", " ", s).strip()


# Rank → score
RANK_SCORE = {
    "sahabi":      1.00,
    "thiqa_thabt": 0.95,
    "thiqa":       0.90,
    "saduq":       0.75,
    "saduq_yahim": 0.60,
    "maqbul":      0.50,
    "majhul":      0.35,
    "daif":        0.25,
    "matruk":      0.10,
    "kadhdhab":    0.00,
}

# Order matters: checked top-to-bottom, first match wins.
# Put negations and strong-negative patterns BEFORE their positive counterparts,
# and longer phrases BEFORE shorter ones.
RANK_PATTERNS: list[tuple[str, re.Pattern]] = [
    # Sahabi — "له صحبة", feminine "لها صحبة", etc.
    ("sahabi", re.compile(
        r"له[ا]?\s+صحبة|من\s+الصحابة|صحابي(?:\s+جليل)?|صحابية|"
        r"أسلم\s+يوم\s+الفتح|شهد\s+بدرا"
    )),

    # kadhdhab — liar / fabricator
    ("kadhdhab", re.compile(
        r"كذاب|وضاع|يضع\s+(?:ال)?حديث|يكذب|دجال|"
        r"ركن\s+من\s+أركان\s+الكذب|وضاع\s+للحديث"
    )),

    # matruk — abandoned, hadith not written
    ("matruk", re.compile(
        r"متروك|ذاهب\s+الحديث|واهي\s+الحديث|واه|"
        r"ليس\s+(?:حديثه\s+)?بشيء|"
        r"لا\s+يكتب\s+حديثه|"
        r"ساقط|هالك|فاحش\s+الغلط|ركن\s+الضعف"
    )),

    # daif — including negations of positive
    ("daif", re.compile(
        r"منكر\s+الحديث|"
        r"ليس\s+(?:ب)?ثقة|"
        r"غير\s+ثقة|"
        r"لا\s+يحتج\s+به|"
        r"ضعيف|"
        r"لين\s+جدا|"
        r"ليس\s+بالقوي|ليس\s+بقوي|"
        r"ليس\s+بالحافظ|"
        r"ليس\s+بذاك(?:\s+القوي|\s+المتين)?|"
        r"يخطئ\s+كثيرا|يغرب\s+كثيرا|"
        r"مضطرب\s+(?:ال)?حديث|"
        r"في\s+حديثه\s+نظر|فيه\s+نظر|"
        r"كثير\s+الخطأ|"
        r"لا\s+يتابع"
    )),

    # majhul — unknown identity / state
    ("majhul", re.compile(
        r"مجهول(?:\s+(?:ال)?حال|\s+(?:ال)?عين)?|"
        r"لا\s+يعرف(?:\s+حاله)?|"
        r"لا\s+أعرفه|لا\s+أعرف\s+حاله|"
        r"مبهم"
    )),

    # maqbul — acceptable when corroborated
    ("maqbul", re.compile(
        r"مقبول|لين\s+(?:ال)?حديث|مستور|فيه\s+لين|فيه\s+شيء|"
        r"ليس\s+بالمتين|يعتبر\s+به|"
        r"^شيخ$|\bشيخ\b|"
        r"كان\s+قليل\s+(?:ال)?حديث"
    )),

    # saduq with errors
    ("saduq_yahim", re.compile(
        r"صدوق\s+(?:يهم|يخطئ|سيء\s+(?:ال)?حفظ|له\s+أوهام|في\s+حفظه\s+شيء|يغرب)|"
        r"صالح\s+(?:ال)?حديث|"
        r"ثقة\s+يخطئ|"
        r"حسن\s+(?:ال)?حديث|"
        r"ربما\s+(?:أخطأ|يخطئ|وهم)|"
        r"^يخطئ$|^وهم$|له\s+أوهام"
    )),

    # saduq — truthful
    ("saduq", re.compile(
        r"صدوق|"
        r"لا\s+بأس\s+به|"
        r"ليس\s+به\s+بأس(?:\s+إن\s+شاء\s+الله)?|"
        r"ما\s+أرى\s+به\s+بأسا|"
        r"محله\s+(?:ال)?صدق|"
        r"محل\s+الصدق|"
        r"مستقيم\s+(?:ال)?حديث|"
        r"يكتب\s+حديثه"
    )),

    # thiqa with emphasis — top tier praise
    ("thiqa_thabt", re.compile(
        r"ثقة\s+(?:ثقة|ثبت|حافظ|حجة|مأمون|إمام|جليل)|"
        r"ثبت\s+حجة|ثبت\s+إمام|"
        r"حافظ\s+(?:إمام|حجة|ثبت)|"
        r"إمام\s+(?:حجة|حافظ)|"
        r"أثبت\s+الناس|"
        r"من\s+كبار\s+(?:ال)?أئمة|"
        r"ثبت\s+ثبت"
    )),

    # thiqa — standard trustworthy
    ("thiqa", re.compile(
        r"\bثقة\b|"
        r"كان\s+ثقة|"
        r"ذكره?ا?\s+(?:ابن\s+حبان\s+)?في\s+(?:كتاب\s+)?(?:ال)?ثقات|"
        r"مأمون|"
        r"\bثبت\b|"
        r"\bحجة\b|"
        r"\bحافظ\b|"
        r"\bإمام\b|"
        r"أثنى\s+عليه\s+خيرا|"
        r"وثقه"
    )),
]


def classify(evaluation_ar: str) -> str | None:
    t = strip(evaluation_ar or "")
    if not t:
        return None
    for rank, pat in RANK_PATTERNS:
        if pat.search(t):
            return rank
    # Catch-all: "صالح" alone → maqbul (acceptable)
    if re.search(r"\bصالح\b", t):
        return "maqbul"
    return None


async def main():
    async with async_session() as s:
        rows = (await s.execute(text("SELECT id, evaluation_ar FROM jarh_tadil"))).fetchall()
        print(f"Scoring {len(rows)} evaluations...")

        classified: list[tuple[int, str | None]] = []
        counts = Counter()
        for eid, ev in rows:
            rank = classify(ev)
            classified.append((eid, rank))
            counts[rank or "unclassified"] += 1

        for r, n in sorted(counts.items(), key=lambda x: -x[1]):
            pct = n * 100 / len(rows)
            score = RANK_SCORE.get(r, None)
            score_s = f"score={score:.2f}" if score is not None else ""
            print(f"  {r:15s} {n:6d}  ({pct:5.1f}%)  {score_s}")

        print("\nWriting evaluation_type updates...")
        for batch_start in range(0, len(classified), 1000):
            batch = classified[batch_start:batch_start + 1000]
            values = ",".join(
                f"({eid}, '" + (rank or "unknown") + "')"
                for eid, rank in batch
            )
            await s.execute(text(
                f"UPDATE jarh_tadil SET evaluation_type = v.rank "
                f"FROM (VALUES {values}) AS v(id, rank) WHERE jarh_tadil.id = v.id"
            ))
        await s.commit()
        print(f"  wrote {len(classified)}")

        # Aggregate reliability per narrator: mean of rank scores, excluding 'unknown'.
        # Reset first so narrators whose only evaluations were 'unknown' get NULL.
        print("\nAggregating per-narrator reliability (excluding 'unknown')...")
        score_case = "CASE evaluation_type " + " ".join(
            f"WHEN '{r}' THEN {s}" for r, s in RANK_SCORE.items()
        ) + " END"  # unknown → no CASE match → NULL; also excluded by WHERE

        await s.execute(text("UPDATE narrators SET reliability_score = NULL"))
        await s.execute(text(f"""
            UPDATE narrators SET reliability_score = agg.score FROM (
                SELECT narrator_id, AVG({score_case}) AS score
                FROM jarh_tadil
                WHERE evaluation_type <> 'unknown'
                GROUP BY narrator_id
            ) agg
            WHERE narrators.id = agg.narrator_id
        """))

        # Sahabi floor: all Companions (tabaqah=1) are considered 'adl by consensus
        # (الصحابة كلهم عدول). Override any computed score and fill NULLs.
        sahabi_result = await s.execute(text(
            "UPDATE narrators SET reliability_score = 1.0 WHERE tabaqah = 1"
        ))
        print(f"  sahabi floor applied to {sahabi_result.rowcount} narrators (tabaqah=1 → 1.0)")

        await s.commit()

        stats = (await s.execute(text("""
            SELECT
              COUNT(*) FILTER (WHERE reliability_score IS NOT NULL) AS scored,
              COUNT(*) FILTER (WHERE reliability_score IS NULL) AS unscored,
              ROUND(AVG(reliability_score)::numeric, 3) AS avg_score,
              ROUND(MIN(reliability_score)::numeric, 3) AS min_score,
              ROUND(MAX(reliability_score)::numeric, 3) AS max_score
            FROM narrators
        """))).fetchone()
        print(f"  scored   : {stats[0]}")
        print(f"  unscored : {stats[1]}")
        print(f"  avg/min/max: {stats[2]} / {stats[3]} / {stats[4]}")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
