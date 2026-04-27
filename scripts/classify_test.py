"""Heuristic classifier for Muwatta hadith types, scored against hand labels."""

import asyncio
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy import text

from hadith.db.session import async_session, engine

DIACRITICS_RE = re.compile(r"[ً-ٰٟۖ-ۭ]")
TATWEEL_RE = re.compile(r"[ـ]")
HONORIFIC_RE = re.compile(r"\s*صلى\s+الله\s+عليه\s+وسلم\s*")


def strip_d(s: str) -> str:
    s = DIACRITICS_RE.sub("", s)
    s = TATWEEL_RE.sub("", s)
    return re.sub(r"\s+", " ", s).strip()


# Common Companion names as they appear in Muwatta prose. Includes kunya/short forms
# since the isnad often uses those rather than full names.
SAHABI_NAMES = [
    "عمر بن الخطاب", "عثمان بن عفان", "علي بن أبي طالب", "أبي بكر الصديق",
    "عبد الله بن عمر", "عبد الله بن عباس", "عبد الله بن مسعود", "عبد الله بن زيد",
    "ابن عمر", "ابن عباس", "ابن مسعود",
    "عائشة", "أم سلمة", "أم حبيبة", "حفصة", "فاطمة", "صفية", "ميمونة",
    "أبي هريرة", "أبو هريرة",
    "أنس بن مالك", "أنس",
    "أبي سعيد الخدري", "أبو سعيد الخدري", "أبي سعيد",
    "جابر بن عبد الله", "جابر",
    "زيد بن ثابت", "رافع بن خديج", "سهل بن أبي حثمة", "سعد بن أبي وقاص",
    "هبار بن الأسود", "معاذ بن جبل", "الضحاك بن خليفة",
    "سعد بن معاذ", "عبد الرحمن بن عوف", "سلمان الفارسي", "بلال", "خديجة",
    "أبي موسى الأشعري", "أبو موسى الأشعري",
    "عبد الله بن عمرو", "البراء بن عازب", "حذيفة", "أبي قتادة", "أبو قتادة",
    "عبادة بن الصامت", "أبي الدرداء", "أبو الدرداء",
    "جبير بن مطعم", "عثمان بن أبي العاص", "أبي أيوب", "أبو أيوب",
    "عدي بن حاتم", "حذيفة بن اليمان", "سهل بن سعد",
    "عمر",  # bare — risk of false match with tabi'in named Umar, but rare
]

ACTION_VERBS = (
    r"(?:قال|قالت|يقول|تقول|كان|كانت|يكون|أن|إن|فعل|فعلت|يفعل|"
    r"أمر|أمرت|يأمر|نهى|ينهى|دعا|تدعو|"
    r"خرج|خرجت|يخرج|دخل|دخلت|يدخل|أتى|أتي|أتت|جاء|جاءت|يجيء|"
    r"أقبل|أقبلت|أدبر|أدبرت|قدم|قدمت|"
    r"سأل|سئل|سألت|سئلت|يسأل|"
    r"رأى|رأت|رأيت|يرى|ترى|سمع|سمعت|يسمع|"
    r"قضى|يقضي|حكم|يحكم|"
    r"صام|يصوم|صلى|يصلي|صلت|حج|يحج|"
    r"توفي|توفيت|مات|ماتت|هلك|هلكت|"
    r"طلق|طلقت|تزوج|تزوجت|"
    r"غسل|طاف|وقف|ذبح|نحر|احتجم|مر|ركب|مشى|"
    r"نزل|أنزل|كتب|كتبت|جلد|سرق|سرقت|عزى|"
    r"بعث|أرسل|هم|حدث|خطب"
    r")"
)


PREP_BRIDGES = r"(?:إلى|على|من|في|عند|مع|عليه|له|لها|لهم|إليه|إليها|معه|عنه)"

# Prophet-name forms recognized in marfu' detection.
PROPHET_NAME = r"(?:رسول\s+الله|النبي|الرسول|نبي\s+الله|نبينا)"

# Marfu' markers that are independent of "action" detection.
# "عن النبي / عن رسول الله / عن نبي الله" is a transmission pattern meaning "from the Prophet".
# "رفعه" / "يرفعه" is the classical idiom for tracing back to the Prophet.
EXPLICIT_MARFU_RE = re.compile(
    rf"عن\s+{PROPHET_NAME}|"
    r"\bرفعه\b|\bيرفعه\b|رفع\s+الحديث|رواية\s+مرفوعة|مرفوعا"
)


def has_prophet_action(text: str) -> bool:
    """Detect Prophet as active subject (not descriptive reference like زوج النبي)."""
    # Strip honorific so صلى doesn't trigger as an action verb
    t = HONORIFIC_RE.sub(" ", text)

    # Explicit transmission-from-Prophet or رفعه — always marfu'-indicating
    if EXPLICIT_MARFU_RE.search(t):
        return True

    non_action_prefixes = {
        "زوج", "زوجة", "أصحاب", "صحابة", "صحبة", "عهد", "بيت", "مسجد",
        "هجرة", "مولى", "خاتم", "سنة", "بنت", "بعد", "خلف", "قبل",
        "أمة", "زمن", "زمان", "قبر", "دية", "غزوة", "عم", "دار", "يد",
    }

    for m in re.finditer(PROPHET_NAME, t):
        before_slice = t[max(0, m.start() - 40): m.start()]
        last_word_m = re.search(r"(\S+)\s*$", before_slice)
        if last_word_m and last_word_m.group(1) in non_action_prefixes:
            continue

        after_text = t[m.end(): m.end() + 60]

        # verb directly before Prophet (allowing clitic suffix + optional preposition).
        # Also allow optional ف/و/ثم prefix on the verb so فقال / وقال match.
        if re.search(rf"(?:[فو]|ثم\s+)?{ACTION_VERBS}\S*\s+(?:{PREP_BRIDGES}\s+)?$", before_slice):
            return True
        if re.search(rf"^\s*(?:[فو]|ثم\s+)?{ACTION_VERBS}", after_text):
            return True

    return False


def sahabi_in_text(text: str) -> bool:
    """Check if any sahabi name appears in the first ~700 chars as a meaningful reference.

    Accepts: (transmission or verb with optional clitic) + optional preposition/pronoun + sahabi name.
    Also accepts bare appearance of a sahabi full name (>= 3 tokens) to avoid false positives.
    """
    zone = text[:700]
    # Verbs/transmission words that might precede a sahabi, possibly with clitic suffix and prep
    prefix_pat = (
        r"(?:عن|أن|إلى|من|على|أخبر\S*|حدث\S*|سمع\S*|قال|قالت|كان|كانت|كانوا|"
        r"رأى|رأت|رأيت|خرج\S*|دخل\S*|جاء\S*|أتى|أتي|أتت|"
        r"فعل\S*|أمر\S*|نهى|سأل\S*|سئل\S*|كتب\S*|جلد\S*|قضى|حكم\S*|ذكر\S*|"
        r"طلق\S*|تزوج\S*|مات\S*|هلك\S*|سرق\S*|أتاه|أتاها)"
    )
    for name in SAHABI_NAMES:
        # Either prefixed by a transmission/verb, or standalone if the name is distinctive
        if re.search(rf"{prefix_pat}\s+(?:{PREP_BRIDGES}\s+)?{re.escape(name)}", zone):
            return True
        # Distinctive name (2+ words) appearing anywhere — catches "son of sahabi" patterns
        # like "نافع بن جبير بن مطعم" (Jubayr ibn Mut'im is a sahabi) or "ابن أبي قتادة"
        if len(name.split()) >= 2 and re.search(rf"\b{re.escape(name)}\b", zone):
            return True
    return False


def classify(text_ar: str, chain: list[tuple[int, str, int | None]]) -> str | None:
    """
    chain: list of (position, raw_name, matched_tabaqah or None), ordered by position.
           position 0 is closest to Prophet.
    """
    t = strip_d(text_ar)

    # fatwa: Malik's own opinion at the very start
    if re.match(r"^قال\s+مالك", t):
        return "fatwa"

    # balagh: structural balaghah indicator in isnad
    if re.search(r"(?:أنه\s+بلغه|بلغه\s+أن|أنه\s+بلغه)", t[:200]):
        return "balagh"

    # "بلغني" standalone — fallback, only if no proper chain (empty matched chain)
    matched_count = sum(1 for _, _, tab in chain if tab)
    if matched_count <= 1 and re.search(r"\bبلغني\b", t[:400]):
        return "balagh"

    prophet = has_prophet_action(t)

    sahabi_in_chain = any(tab == 1 for _, _, tab in chain if tab)
    sahabi_by_text = sahabi_in_text(t)

    if prophet:
        if sahabi_in_chain or sahabi_by_text:
            return "marfu"
        return "mursal"

    if sahabi_in_chain or sahabi_by_text:
        return "mawquf"

    # Collective tabi'in fatwa: "كانوا يقولون" — typically maqtu'
    if re.search(r"كانوا\s+يقولون|كانا\s+يقولان", t):
        return "maqtu"

    # Fall back to last matched narrator
    last_tab = None
    for pos, name, tab in sorted(chain):
        if tab:
            last_tab = tab
            break

    if last_tab == 1:
        return "mawquf"
    if last_tab:
        return "maqtu"
    return None


# Hand labels for the 50-hadith sample (seed=42, ordered by hadith.id)
LABELS = {
    34475: "mawquf", 34513: "balagh", 34516: "mursal", 34523: "marfu",
    34527: "balagh", 34640: "maqtu", 34651: "mawquf", 34653: "marfu",
    34671: "maqtu", 34690: "marfu", 34747: "marfu", 34780: "maqtu",
    34788: "marfu", 34869: "mawquf", 34902: "mawquf", 34909: "marfu",
    34913: "balagh", 34919: "marfu", 34938: "mursal", 34963: "mursal",
    35025: "maqtu", 35031: "marfu", 35151: "marfu", 35158: "maqtu",
    35240: "mursal", 35321: "maqtu", 35326: "mawquf", 35327: "mawquf",
    35381: "mawquf", 35496: "marfu", 35578: "mawquf", 35611: "balagh",
    35668: "marfu", 35671: "mawquf", 35694: "maqtu", 35771: "marfu",
    35792: "maqtu", 35847: "marfu", 35891: "mawquf", 35898: "mawquf",
    35928: "mursal", 35970: "mawquf", 35978: "mawquf", 35980: "mawquf",
    36016: "maqtu", 36025: "mawquf", 36112: "mawquf", 36119: "mawquf",
    36242: "marfu", 36289: "balagh",
}


async def main():
    hadith_ids = list(LABELS.keys())
    async with async_session() as s:
        result = await s.execute(text("""
            SELECT h.id, h.text_ar, cn.position, cn.raw_name, n.tabaqah
            FROM hadiths h
            LEFT JOIN chain_narrators cn ON cn.hadith_id = h.id
            LEFT JOIN narrators n ON n.id = cn.narrator_id
            WHERE h.id = ANY(:ids)
            ORDER BY h.id, cn.position
        """), {"ids": hadith_ids})
        rows = result.fetchall()

    # Group by hadith
    hadiths: dict[int, dict] = {}
    for hid, text_ar, pos, raw_name, tab in rows:
        if hid not in hadiths:
            hadiths[hid] = {"text_ar": text_ar, "chain": []}
        if pos is not None:
            hadiths[hid]["chain"].append((pos, raw_name or "", tab))

    correct = 0
    mistakes = []
    by_type: dict[str, list[int]] = {}
    for hid, expected in LABELS.items():
        h = hadiths[hid]
        got = classify(h["text_ar"], h["chain"])
        by_type.setdefault(expected, [0, 0])
        by_type[expected][1] += 1
        if got == expected:
            correct += 1
            by_type[expected][0] += 1
        else:
            mistakes.append((hid, expected, got, h["text_ar"][:180], h["chain"][:5]))

    print(f"\nAccuracy: {correct}/{len(LABELS)} = {correct * 100 / len(LABELS):.1f}%\n")
    print("By type:")
    for t, (right, total) in sorted(by_type.items()):
        print(f"  {t:8s}: {right}/{total} ({right * 100 / total:.0f}%)")

    if mistakes:
        print(f"\nMistakes ({len(mistakes)}):")
        for hid, exp, got, preview, chain in mistakes:
            print(f"  id={hid} expected={exp} got={got}")
            print(f"    chain: {chain}")
            print(f"    text:  {preview}")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
