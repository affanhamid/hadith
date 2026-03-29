"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

const BOOKS = ["", "Sahih Bukhari", "Sahih Muslim", "Sunan Abi Da'ud", "Jami' al-Tirmidhi", "Sunan an-Nasa'i", "Sunan Ibn Majah"];

interface HadithItem {
  id: number;
  hadith_no: string;
  book_en: string;
  book_ar: string;
  chapter: string;
  text_ar: string;
  text_en: string;
}

export default function HadithList() {
  const [hadiths, setHadiths] = useState<HadithItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [book, setBook] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    fetch(`/api/hadiths?q=${encodeURIComponent(search)}&book=${encodeURIComponent(book)}&page=${page}&per_page=30`)
      .then((r) => r.json())
      .then((data) => {
        setHadiths(data.data);
        setTotal(data.total);
        setPages(data.pages);
        setLoading(false);
      });
  }, [page, search, book]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    setSearch(query);
  };

  return (
    <div>
      <div className="mb-8">
        <h1 className="text-3xl font-bold mb-2">الأحاديث</h1>
        <p className="text-neutral-500 font-[family-name:var(--font-geist)] text-sm">
          {total.toLocaleString()} hadith from the Kutub al-Sittah
        </p>
      </div>

      <form onSubmit={handleSearch} className="mb-6 flex gap-2">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="ابحث في الأحاديث..."
          className="flex-1 px-4 py-2 bg-neutral-900 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-amber-500 text-lg text-neutral-100 placeholder-neutral-500"
        />
        <select
          value={book}
          onChange={(e) => { setBook(e.target.value); setPage(1); }}
          className="px-4 py-2 bg-neutral-900 border border-neutral-700 rounded-lg text-neutral-300 font-[family-name:var(--font-geist)] text-sm"
        >
          <option value="">All Books</option>
          {BOOKS.filter(Boolean).map((b) => <option key={b} value={b}>{b}</option>)}
        </select>
        <button type="submit" className="px-6 py-2 bg-amber-600 text-white rounded-lg hover:bg-amber-500 font-[family-name:var(--font-geist)]">
          Search
        </button>
      </form>

      {loading ? (
        <div className="text-center py-12 text-neutral-500">Loading...</div>
      ) : (
        <>
          <div className="space-y-4">
            {hadiths.map((h) => (
              <Link key={h.id} href={`/hadith/${h.id}`} className="block bg-neutral-900 rounded-xl border border-neutral-800 p-5 hover:border-neutral-600 transition-colors">
                <div className="flex items-center gap-3 mb-3 font-[family-name:var(--font-geist)] text-xs text-neutral-500">
                  <span className="px-2 py-0.5 bg-neutral-800 rounded">{h.book_en}</span>
                  <span>#{h.hadith_no}</span>
                  <span className="font-[family-name:var(--font-arabic)]">{h.chapter}</span>
                </div>
                <p className="text-neutral-300 leading-relaxed line-clamp-3">{h.text_ar}</p>
                {h.text_en && (
                  <p className="mt-2 text-neutral-500 text-sm font-[family-name:var(--font-geist)] line-clamp-2 dir-ltr text-left" dir="ltr">{h.text_en}</p>
                )}
              </Link>
            ))}
          </div>

          <div className="mt-6 flex items-center justify-between font-[family-name:var(--font-geist)] text-sm">
            <button onClick={() => setPage(Math.max(1, page - 1))} disabled={page === 1} className="px-4 py-2 bg-neutral-900 border border-neutral-700 text-neutral-300 rounded-lg disabled:opacity-30 hover:bg-neutral-800">
              Previous
            </button>
            <span className="text-neutral-500">Page {page} of {pages}</span>
            <button onClick={() => setPage(Math.min(pages, page + 1))} disabled={page === pages} className="px-4 py-2 bg-neutral-900 border border-neutral-700 text-neutral-300 rounded-lg disabled:opacity-30 hover:bg-neutral-800">
              Next
            </button>
          </div>
        </>
      )}
    </div>
  );
}
