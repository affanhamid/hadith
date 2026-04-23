"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

const BOOKS = ["", "Sahih Bukhari", "Sahih Muslim", "Sunan Abi Da'ud", "Jami' al-Tirmidhi", "Sunan an-Nasa'i", "Sunan Ibn Majah", "Muwatta Malik", "Sunan ad-Darimi"];

type HadithType = "marfu" | "mawquf" | "maqtu" | "mursal" | "balagh" | "fatwa";

const TYPE_STYLES: Record<HadithType, { label: string; ar: string; cls: string }> = {
  marfu:  { label: "Marfu'",  ar: "مرفوع",  cls: "bg-amber-900/40 text-amber-300 border-amber-800" },
  mawquf: { label: "Mawquf",  ar: "موقوف",  cls: "bg-sky-900/40 text-sky-300 border-sky-800" },
  maqtu:  { label: "Maqtu'",  ar: "مقطوع",  cls: "bg-purple-900/40 text-purple-300 border-purple-800" },
  mursal: { label: "Mursal",  ar: "مرسل",   cls: "bg-orange-900/40 text-orange-300 border-orange-800" },
  balagh: { label: "Balagh",  ar: "بلاغ",   cls: "bg-neutral-700/60 text-neutral-300 border-neutral-600" },
  fatwa:  { label: "Fatwa",   ar: "فتوى",   cls: "bg-teal-900/40 text-teal-300 border-teal-800" },
};

function TypeBadge({ type }: { type: string | null | undefined }) {
  if (!type) return null;
  const s = TYPE_STYLES[type as HadithType];
  if (!s) return null;
  return (
    <span className={`inline-block px-2 py-0.5 text-xs rounded border font-[family-name:var(--font-geist)] ${s.cls}`} title={s.ar}>
      {s.label}
    </span>
  );
}

interface HadithItem {
  id: number;
  slug: string | null;
  hadith_no: string;
  book_en: string;
  book_ar: string;
  chapter: string;
  text_ar: string;
  text_en: string;
  hadith_type: string | null;
}

interface ChainNarrator {
  position: number;
  raw_name: string;
  narrator_id: number | null;
  similarity: number | null;
  full_name_ar: string | null;
  kunyah: string | null;
  tabaqah: number | null;
  death_year_ah: number | null;
  reliability_score: number | null;
}

function reliabilityStyles(score: number | null) {
  if (score == null) return null;
  const hue = Math.round(score * 120);
  return {
    dot: `hsl(${hue}, 65%, 50%)`,
    text: `hsl(${hue}, 70%, 70%)`,
    border: `hsl(${hue}, 55%, 40%)`,
    bg: `hsl(${hue}, 55%, 20%)`,
  };
}

interface HadithDetail {
  id: number;
  slug: string | null;
  hadith_no: string;
  book_en: string;
  book_ar: string;
  chapter: string;
  text_ar: string;
  text_en: string;
  hadith_type: string | null;
  chain: ChainNarrator[];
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
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<HadithDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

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

  useEffect(() => {
    if (selectedId === null) return;
    setDetailLoading(true);
    setDetail(null);
    fetch(`/api/hadiths/${selectedId}`)
      .then((r) => r.json())
      .then((data) => {
        setDetail(data);
        setDetailLoading(false);
      });
  }, [selectedId]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    setSearch(query);
  };

  return (
    <div>
      <div className="mb-6">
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
          placeholder="ابحث بالعربية أو English..."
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

      <div className={`grid grid-cols-1 gap-4 ${selectedId !== null ? "lg:grid-cols-2" : ""}`} dir="ltr">
        <div className="min-w-0">
          {loading ? (
            <div className="text-center py-12 text-neutral-500">Loading...</div>
          ) : (
            <>
              <div className="space-y-3 max-h-[75vh] overflow-y-auto pr-1">
                {hadiths.map((h) => (
                  <button
                    key={h.id}
                    onClick={() => setSelectedId(h.id)}
                    className={`block w-full text-right bg-neutral-900 rounded-xl border p-4 hover:border-neutral-600 transition-colors ${
                      selectedId === h.id ? "border-amber-600 ring-1 ring-amber-600" : "border-neutral-800"
                    }`}
                    dir="rtl"
                  >
                    <div className="flex items-center gap-3 mb-2 font-[family-name:var(--font-geist)] text-xs text-neutral-500" dir="ltr">
                      <span className="px-2 py-0.5 bg-neutral-800 rounded font-mono">{h.slug ?? h.book_en}</span>
                      <TypeBadge type={h.hadith_type} />
                      <span className="font-[family-name:var(--font-arabic)]">{h.chapter}</span>
                    </div>
                    <p className="text-neutral-300 leading-relaxed line-clamp-3">{h.text_ar}</p>
                    {h.text_en && (
                      <p className="mt-2 text-neutral-500 text-sm font-[family-name:var(--font-geist)] line-clamp-2" dir="ltr">{h.text_en}</p>
                    )}
                  </button>
                ))}
              </div>

              <div className="mt-4 flex items-center justify-between font-[family-name:var(--font-geist)] text-sm">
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

        {selectedId !== null && (
          <div className="min-w-0 lg:sticky lg:top-4 lg:self-start max-h-[85vh] overflow-y-auto" dir="rtl">
            {detailLoading || !detail ? (
              <div className="text-center py-12 text-neutral-500">Loading...</div>
            ) : (
              <>
                <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-5 mb-4">
                  <div className="flex items-center justify-between gap-3 mb-3 font-[family-name:var(--font-geist)] text-xs text-neutral-500" dir="ltr">
                    <div className="flex items-center gap-3">
                      <span className="px-2 py-1 bg-amber-900/30 text-amber-500 rounded border border-amber-800 font-mono">{detail.slug ?? detail.book_en}</span>
                      <span>{detail.book_en}</span>
                      <TypeBadge type={detail.hadith_type} />
                      <span className="font-[family-name:var(--font-arabic)]">{detail.chapter}</span>
                    </div>
                    <button
                      onClick={() => { setSelectedId(null); setDetail(null); }}
                      className="text-neutral-500 hover:text-neutral-200 text-lg leading-none px-2"
                      aria-label="Close"
                    >
                      ×
                    </button>
                  </div>
                  <p className="text-neutral-200 leading-loose">{detail.text_ar}</p>
                  {detail.text_en && (
                    <p className="mt-4 pt-4 border-t border-neutral-800 text-neutral-400 font-[family-name:var(--font-geist)] text-sm leading-relaxed" dir="ltr">{detail.text_en}</p>
                  )}
                </div>

                <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-5">
                  <h2 className="text-base font-bold mb-3">
                    سلسلة الإسناد
                    <span className="text-xs font-normal text-neutral-500 font-[family-name:var(--font-geist)] mr-2">({detail.chain.length} narrators)</span>
                  </h2>

                  <div className="flex flex-col gap-1">
                    {detail.chain.map((c, i) => {
                      const rs = reliabilityStyles(c.reliability_score);
                      const dotColor = rs?.dot ?? (c.narrator_id ? "#d97706" : "#525252");
                      return (
                        <div key={i} className="flex items-center gap-3">
                          <div className="flex flex-col items-center w-8">
                            <div className="w-3 h-3 rounded-full" style={{ backgroundColor: dotColor }} />
                            {i < detail.chain.length - 1 && <div className="w-0.5 h-8 bg-neutral-700" />}
                          </div>
                          <div className="flex-1 py-1.5">
                            <div className="flex items-center gap-2 flex-wrap">
                              {c.narrator_id ? (
                                <Link href={`/narrator/${c.narrator_id}`} className="text-amber-500 hover:text-amber-400 font-semibold text-sm">
                                  {c.full_name_ar}
                                </Link>
                              ) : (
                                <span className="text-neutral-400 text-sm">{c.raw_name || "Unknown"}</span>
                              )}
                              {rs && (
                                <span
                                  className="inline-block px-1.5 py-0.5 text-[10px] rounded border font-[family-name:var(--font-geist)]"
                                  style={{ backgroundColor: rs.bg, color: rs.text, borderColor: rs.border }}
                                  title={`Reliability: ${Math.round((c.reliability_score ?? 0) * 100)}%`}
                                >
                                  {Math.round((c.reliability_score ?? 0) * 100)}%
                                </span>
                              )}
                            </div>
                            <div className="flex gap-2 mt-0.5 font-[family-name:var(--font-geist)] text-xs text-neutral-600">
                              {c.tabaqah && <span>T{c.tabaqah}</span>}
                              {c.death_year_ah && <span>d.{c.death_year_ah} AH</span>}
                              {c.kunyah && <span className="font-[family-name:var(--font-arabic)]">{c.kunyah}</span>}
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
