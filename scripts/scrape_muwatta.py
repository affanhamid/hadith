"""Scrape a sunnah.com collection (Muwatta, Darimi, etc.) — book-by-book HTML + parsed JSON.

Outputs:
  data/{out_dir}/raw/book_{N}.html       — original HTML (audit/resume)
  data/{out_dir}/parsed/book_{N}.json    — structured dicts
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

BASE = "https://sunnah.com"
UA = "Mozilla/5.0 (hadith-research; contact: affanhamid007@gmail.com)"

# collection slug → (out_dir_name, book_count)
COLLECTIONS = {
    "malik": ("muwatta", 61),
    "darimi": ("darimi", 23),
}


def clean(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def parse_book_html(html: str, book_no: int) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")

    # Book title (Arabic + English) — from page header
    ar_title = soup.select_one(".book_page_arabic_name")
    en_title = soup.select_one(".book_page_english_name")
    book_ar = clean(ar_title.get_text()) if ar_title else ""
    book_en = clean(en_title.get_text()) if en_title else ""

    hadiths = []
    for container in soup.select("div.actualHadithContainer"):
        container_id = container.get("id", "")
        urn_match = re.match(r"h(\d+)$", container_id)
        if not urn_match:
            # Empty placeholder entries (id="h" with no number) — skip
            continue
        urn = urn_match.group(1)

        # English
        en_el = container.select_one(".english_hadith_full .text_details")
        text_en = clean(en_el.get_text(" ")) if en_el else ""

        # Arabic — sanad spans + matn span, combined in document order
        ar_full_el = container.select_one(".arabic_hadith_full")
        text_ar = clean(ar_full_el.get_text(" ")) if ar_full_el else ""

        sanad_el = container.select_one(".arabic_sanad")
        arabic_sanad = clean(sanad_el.get_text(" ")) if sanad_el else ""

        matn_el = container.select_one(".arabic_text_details")
        arabic_matn = clean(matn_el.get_text(" ")) if matn_el else ""

        # References (USC-MSA + Arabic)
        usc_ref = ""
        arabic_ref = ""
        ref_table = container.select_one("table.hadith_reference")
        if ref_table:
            for row in ref_table.select("tr"):
                cells = row.select("td")
                if len(cells) < 2:
                    continue
                label = clean(cells[0].get_text())
                value = clean(cells[1].get_text()).lstrip(":").strip()
                if "USC-MSA" in label:
                    usc_ref = value
                elif "Arabic" in label:
                    arabic_ref = value

        # Skip fully empty entries
        if not text_ar and not text_en:
            continue

        hadiths.append({
            "urn": urn,
            "book_no": book_no,
            "book_ar": book_ar,
            "book_en": book_en,
            "text_ar": text_ar,
            "arabic_sanad": arabic_sanad,
            "arabic_matn": arabic_matn,
            "text_en": text_en,
            "usc_ref": usc_ref,
            "arabic_ref": arabic_ref,
        })

    return hadiths


def scrape_book(client: httpx.Client, collection: str, book_no: int, raw_dir: Path, parsed_dir: Path, force: bool = False) -> list[dict]:
    raw_path = raw_dir / f"book_{book_no}.html"
    parsed_path = parsed_dir / f"book_{book_no}.json"

    if not force and parsed_path.exists():
        return json.loads(parsed_path.read_text())

    if not force and raw_path.exists():
        html = raw_path.read_text()
    else:
        url = f"{BASE}/{collection}/{book_no}"
        r = client.get(url, timeout=30.0)
        r.raise_for_status()
        html = r.text
        raw_path.write_text(html)

    hadiths = parse_book_html(html, book_no)
    parsed_path.write_text(json.dumps(hadiths, ensure_ascii=False, indent=2))
    return hadiths


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--collection", default="malik", choices=list(COLLECTIONS.keys()))
    parser.add_argument("--book", type=int, help="Single book to scrape for testing")
    parser.add_argument("--force", action="store_true", help="Re-fetch even if cached")
    parser.add_argument("--delay", type=float, default=0.5, help="Seconds between requests")
    args = parser.parse_args()

    out_name, book_count = COLLECTIONS[args.collection]
    out_dir = Path(__file__).parent.parent / "data" / out_name
    raw_dir = out_dir / "raw"
    parsed_dir = out_dir / "parsed"
    raw_dir.mkdir(parents=True, exist_ok=True)
    parsed_dir.mkdir(parents=True, exist_ok=True)

    books_to_scrape = [args.book] if args.book else list(range(1, book_count + 1))

    total = 0
    with httpx.Client(headers={"User-Agent": UA}, follow_redirects=True) as client:
        for n in books_to_scrape:
            try:
                raw_existed = (raw_dir / f"book_{n}.html").exists() and not args.force
                hadiths = scrape_book(client, args.collection, n, raw_dir, parsed_dir, force=args.force)
                total += len(hadiths)
                print(f"  book {n:2d}: {len(hadiths):4d} hadith  {'(cached)' if raw_existed else ''}", flush=True)
                if not raw_existed:
                    time.sleep(args.delay)
            except Exception as e:
                print(f"  book {n:2d}: FAILED — {e}", file=sys.stderr, flush=True)

    print(f"\nTotal: {total} hadith across {len(books_to_scrape)} books → {parsed_dir}")


if __name__ == "__main__":
    main()
