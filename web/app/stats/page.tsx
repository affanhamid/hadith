"use client";

import { useEffect, useState } from "react";

const API = "";

interface Stats {
  narrators: number;
  hadiths: number;
  chain_links: number;
  matched_links: number;
  evaluations: number;
  aliases: number;
  books: { title_en: string; title_ar: string; count: number }[];
  tabaqat: { tabaqah: number; count: number }[];
  top_scholars: { scholar: string; count: number }[];
}

export default function StatsPage() {
  const [stats, setStats] = useState<Stats | null>(null);

  useEffect(() => {
    fetch(`${API}/api/stats`)
      .then((r) => r.json())
      .then(setStats);
  }, []);

  if (!stats) return <div className="text-center py-12 text-neutral-500">Loading...</div>;

  const maxTabaqah = Math.max(...stats.tabaqat.map((t) => t.count));
  const maxScholar = Math.max(...stats.top_scholars.map((s) => s.count));

  return (
    <div>
      <h1 className="text-3xl font-bold mb-8">إحصائيات</h1>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-8">
        {[
          { label: "Narrators", value: stats.narrators },
          { label: "Hadith", value: stats.hadiths },
          { label: "Chain Links", value: stats.chain_links },
          { label: "Matched Links", value: stats.matched_links },
          { label: "Evaluations", value: stats.evaluations },
        ].map((s) => (
          <div key={s.label} className="bg-neutral-900 rounded-xl border border-neutral-800 p-4 text-center">
            <div className="text-2xl font-bold font-[family-name:var(--font-geist)] text-amber-500">{s.value.toLocaleString()}</div>
            <div className="text-neutral-500 text-sm font-[family-name:var(--font-geist)]">{s.label}</div>
          </div>
        ))}
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-6">
          <h2 className="text-lg font-bold mb-4">الطبقات</h2>
          <div className="space-y-2">
            {stats.tabaqat.map((t) => (
              <div key={t.tabaqah} className="flex items-center gap-3">
                <span className="w-6 text-left font-[family-name:var(--font-geist)] text-sm text-neutral-500">{t.tabaqah}</span>
                <div className="flex-1 bg-neutral-800 rounded-full h-6 overflow-hidden">
                  <div
                    className="bg-amber-600 h-full rounded-full flex items-center justify-end px-2"
                    style={{ width: `${(t.count / maxTabaqah) * 100}%` }}
                  >
                    <span className="text-white text-xs font-[family-name:var(--font-geist)]">{t.count}</span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-6">
          <h2 className="text-lg font-bold mb-4">أكثر العلماء تقييمًا</h2>
          <div className="space-y-2">
            {stats.top_scholars.map((s) => (
              <div key={s.scholar} className="flex items-center gap-3">
                <span className="w-32 text-sm truncate text-neutral-300">{s.scholar}</span>
                <div className="flex-1 bg-neutral-800 rounded-full h-6 overflow-hidden">
                  <div
                    className="bg-amber-600 h-full rounded-full flex items-center justify-end px-2"
                    style={{ width: `${(s.count / maxScholar) * 100}%` }}
                  >
                    <span className="text-white text-xs font-[family-name:var(--font-geist)]">{s.count}</span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
