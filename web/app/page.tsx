"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

const API = "";

const TABAQAH_LABELS: Record<number, string> = {
  1: "صحابي",
  2: "كبار التابعين",
  3: "الطبقة الوسطى من التابعين",
  4: "جمهور التابعين",
  5: "صغار التابعين",
  6: "عاصر صغار التابعين",
  7: "كبار أتباع التابعين",
  8: "الوسطى من أتباع التابعين",
  9: "صغار أتباع التابعين",
  10: "كبار الآخذين عن تبع الأتباع",
  11: "الوسطى منهم",
  12: "صغارهم",
};

interface Narrator {
  id: number;
  full_name_ar: string;
  kunyah: string | null;
  laqab: string | null;
  nisbah: string | null;
  birth_year_ah: number | null;
  death_year_ah: number | null;
  tabaqah: number | null;
  gender: string;
  entry_type: string;
  reliability_score: number | null;
}

function ReliabilityPill({ score }: { score: number | null | undefined }) {
  if (score == null) return <span className="text-neutral-600 text-xs font-[family-name:var(--font-geist)]">—</span>;
  const hue = Math.round(score * 120);
  return (
    <span
      className="inline-block px-2 py-0.5 text-xs rounded border font-[family-name:var(--font-geist)]"
      style={{
        backgroundColor: `hsl(${hue}, 55%, 20%)`,
        color: `hsl(${hue}, 70%, 75%)`,
        borderColor: `hsl(${hue}, 55%, 40%)`,
      }}
      title={`Reliability score: ${(score * 100).toFixed(0)}%`}
    >
      {(score * 100).toFixed(0)}%
    </span>
  );
}

export default function Home() {
  const [narrators, setNarrators] = useState<Narrator[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    fetch(`${API}/api/narrators?q=${encodeURIComponent(search)}&page=${page}&per_page=50&entry_type=main`)
      .then((r) => r.json())
      .then((data) => {
        setNarrators(data.data);
        setTotal(data.total);
        setPages(data.pages);
        setLoading(false);
      });
  }, [page, search]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    setSearch(query);
  };

  return (
    <div>
      <div className="mb-8">
        <h1 className="text-3xl font-bold mb-2">رجال الحديث</h1>
        <p className="text-neutral-500 font-[family-name:var(--font-geist)] text-sm">
          {total.toLocaleString()} narrators from Tahdhib al-Kamal
        </p>
      </div>

      <form onSubmit={handleSearch} className="mb-6 flex gap-2">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="ابحث عن راوٍ..."
          className="flex-1 px-4 py-2 bg-neutral-900 border border-neutral-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-amber-500 text-lg text-neutral-100 placeholder-neutral-500"
        />
        <button
          type="submit"
          className="px-6 py-2 bg-amber-600 text-white rounded-lg hover:bg-amber-500 font-[family-name:var(--font-geist)]"
        >
          Search
        </button>
      </form>

      {loading ? (
        <div className="text-center py-12 text-neutral-500">Loading...</div>
      ) : (
        <>
          <div className="bg-neutral-900 rounded-xl border border-neutral-800 overflow-hidden">
            <table className="w-full">
              <thead className="bg-neutral-800 text-neutral-400 text-sm font-[family-name:var(--font-geist)]">
                <tr>
                  <th className="px-4 py-3 text-right">Name</th>
                  <th className="px-4 py-3 text-right">Kunyah</th>
                  <th className="px-4 py-3 text-right">Nisbah</th>
                  <th className="px-4 py-3 text-center">Death (AH)</th>
                  <th className="px-4 py-3 text-center">Tabaqah</th>
                  <th className="px-4 py-3 text-center">Reliability</th>
                </tr>
              </thead>
              <tbody>
                {narrators.map((n) => (
                  <tr key={n.id} className="border-t border-neutral-800 hover:bg-neutral-800/50">
                    <td className="px-4 py-3">
                      <Link href={`/narrator/${n.id}`} className="text-amber-500 hover:text-amber-400 font-semibold">
                        {n.full_name_ar}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-neutral-400">{n.kunyah || "—"}</td>
                    <td className="px-4 py-3 text-neutral-500 text-sm">{n.nisbah || "—"}</td>
                    <td className="px-4 py-3 text-center font-[family-name:var(--font-geist)] text-sm text-neutral-400">
                      {n.death_year_ah || "—"}
                    </td>
                    <td className="px-4 py-3 text-center text-sm">
                      {n.tabaqah ? (
                        <span className="inline-block px-2 py-0.5 bg-neutral-800 rounded text-neutral-300" title={TABAQAH_LABELS[n.tabaqah]}>
                          {n.tabaqah}
                        </span>
                      ) : "—"}
                    </td>
                    <td className="px-4 py-3 text-center">
                      <ReliabilityPill score={n.reliability_score} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="mt-6 flex items-center justify-between font-[family-name:var(--font-geist)] text-sm">
            <button
              onClick={() => setPage(Math.max(1, page - 1))}
              disabled={page === 1}
              className="px-4 py-2 bg-neutral-900 border border-neutral-700 text-neutral-300 rounded-lg disabled:opacity-30 hover:bg-neutral-800"
            >
              Previous
            </button>
            <span className="text-neutral-500">
              Page {page} of {pages}
            </span>
            <button
              onClick={() => setPage(Math.min(pages, page + 1))}
              disabled={page === pages}
              className="px-4 py-2 bg-neutral-900 border border-neutral-700 text-neutral-300 rounded-lg disabled:opacity-30 hover:bg-neutral-800"
            >
              Next
            </button>
          </div>
        </>
      )}
    </div>
  );
}
