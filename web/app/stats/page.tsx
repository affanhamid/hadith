"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

interface Stats {
  narrators: number;
  hadiths: number;
  chain_links: number;
  matched_links: number;
  evaluations: number;
  aliases: number;
  sahih_consensus: number;
  reliable_narrators: number;
  books: { title_en: string; title_ar: string; count: number }[];
  tabaqat: { tabaqah: number; count: number }[];
  top_scholars: { scholar: string; count: number }[];
  hadith_types: { type: string; count: number }[];
  eval_ranks: { rank: string; count: number }[];
  reliability_buckets: {
    sahih_tier: number;
    hasan_tier: number;
    weak_tier: number;
    very_weak_tier: number;
    unscored: number;
  };
  top_narrators: { id: number; name: string; reliability_score: number | null; hadith_count: number }[];
  chain_depth: { title_en: string; avg_depth: number }[];
}

const HADITH_TYPE_INFO: Record<string, { label: string; hue: number }> = {
  marfu:        { label: "Marfu'",       hue: 45 },
  mawquf:       { label: "Mawquf",       hue: 210 },
  maqtu:        { label: "Maqtu'",       hue: 280 },
  mursal:       { label: "Mursal",       hue: 25 },
  balagh:       { label: "Balagh",       hue: 0 },
  fatwa:        { label: "Fatwa",        hue: 170 },
  unclassified: { label: "Unclassified", hue: 240 },
};

const RANK_INFO: Record<string, { label: string; score: number }> = {
  sahabi:      { label: "صحابي",     score: 1.00 },
  thiqa_thabt: { label: "ثقة ثبت",   score: 0.95 },
  thiqa:       { label: "ثقة",       score: 0.90 },
  saduq:       { label: "صدوق",      score: 0.75 },
  saduq_yahim: { label: "صدوق يهم",  score: 0.60 },
  maqbul:      { label: "مقبول",     score: 0.50 },
  majhul:      { label: "مجهول",     score: 0.35 },
  daif:        { label: "ضعيف",      score: 0.25 },
  matruk:      { label: "متروك",     score: 0.10 },
  kadhdhab:    { label: "كذاب",      score: 0.00 },
  unknown:     { label: "Unknown",   score: -1 },
};

function hueFor(score: number) { return Math.round(score * 120); }

function Kpi({ label, value, sub }: { label: string; value: number; sub?: string }) {
  return (
    <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-4 text-center">
      <div className="text-2xl font-bold font-[family-name:var(--font-geist)] text-amber-500">{value.toLocaleString()}</div>
      <div className="text-neutral-500 text-sm font-[family-name:var(--font-geist)]">{label}</div>
      {sub && <div className="text-neutral-600 text-xs font-[family-name:var(--font-geist)] mt-1">{sub}</div>}
    </div>
  );
}

function BarRow({ label, count, max, color, sub }: { label: string; count: number; max: number; color: string; sub?: string }) {
  const pct = max > 0 ? (count / max) * 100 : 0;
  return (
    <div className="flex items-center gap-3">
      <span className="w-32 text-sm text-neutral-300 truncate">{label}</span>
      <div className="flex-1 bg-neutral-800 rounded-full h-6 overflow-hidden">
        <div
          className="h-full rounded-full flex items-center justify-end px-2 transition-all"
          style={{ width: `${pct}%`, backgroundColor: color }}
        >
          <span className="text-white text-xs font-[family-name:var(--font-geist)] whitespace-nowrap">
            {count.toLocaleString()}{sub ? ` ${sub}` : ""}
          </span>
        </div>
      </div>
    </div>
  );
}

function DonutLegend({ segments }: { segments: { label: string; count: number; color: string }[] }) {
  const total = segments.reduce((a, b) => a + b.count, 0);
  let cumulative = 0;
  const gradient = segments
    .map((s) => {
      const from = (cumulative / total) * 100;
      cumulative += s.count;
      const to = (cumulative / total) * 100;
      return `${s.color} ${from}% ${to}%`;
    })
    .join(", ");

  return (
    <div className="flex items-center gap-6 flex-wrap">
      <div
        className="w-36 h-36 rounded-full shrink-0"
        style={{ background: `conic-gradient(${gradient})` }}
      >
        <div className="w-full h-full rounded-full flex items-center justify-center" style={{ background: "radial-gradient(circle, #171717 50%, transparent 50%)" }}>
          <div className="text-center">
            <div className="text-sm font-[family-name:var(--font-geist)] text-neutral-500">total</div>
            <div className="font-bold font-[family-name:var(--font-geist)] text-neutral-200">{total.toLocaleString()}</div>
          </div>
        </div>
      </div>
      <div className="flex-1 min-w-0 space-y-1.5 font-[family-name:var(--font-geist)] text-sm">
        {segments.map((s) => (
          <div key={s.label} className="flex items-center gap-2">
            <span className="w-3 h-3 rounded-sm shrink-0" style={{ backgroundColor: s.color }} />
            <span className="text-neutral-300 flex-1">{s.label}</span>
            <span className="text-neutral-500 text-xs tabular-nums">{s.count.toLocaleString()} ({((s.count / total) * 100).toFixed(1)}%)</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function StatsPage() {
  const [stats, setStats] = useState<Stats | null>(null);

  useEffect(() => {
    fetch(`/api/stats`)
      .then((r) => r.json())
      .then(setStats);
  }, []);

  if (!stats) return <div className="text-center py-12 text-neutral-500">Loading...</div>;

  const maxTabaqah = Math.max(...stats.tabaqat.map((t) => t.count));
  const maxScholar = Math.max(...stats.top_scholars.map((s) => s.count));
  const maxBook = Math.max(...stats.books.filter(b => b.count).map((b) => b.count), 1);
  const maxTopNarrator = Math.max(...stats.top_narrators.map((n) => n.hadith_count), 1);
  const maxDepth = Math.max(...stats.chain_depth.map((c) => c.avg_depth), 1);

  const hadithTypeSegments = stats.hadith_types.map((t) => {
    const info = HADITH_TYPE_INFO[t.type] || { label: t.type, hue: 240 };
    return { label: info.label, count: t.count, color: `hsl(${info.hue}, 60%, 50%)` };
  });

  const reliabilitySegments = [
    { label: "Reliable (≥0.90 · thiqa+)", count: stats.reliability_buckets.sahih_tier, color: `hsl(120, 60%, 45%)` },
    { label: "Saduq (0.75–0.89)",           count: stats.reliability_buckets.hasan_tier, color: `hsl(90, 60%, 45%)` },
    { label: "Weak (0.50–0.74)",            count: stats.reliability_buckets.weak_tier, color: `hsl(50, 60%, 50%)` },
    { label: "Very weak (<0.50)",           count: stats.reliability_buckets.very_weak_tier, color: `hsl(10, 65%, 50%)` },
    { label: "Unscored",                    count: stats.reliability_buckets.unscored, color: `hsl(240, 10%, 40%)` },
  ];

  const matchRatePct = (stats.matched_links / Math.max(stats.chain_links, 1)) * 100;
  const sahihPct = (stats.sahih_consensus / Math.max(stats.hadiths, 1)) * 100;

  return (
    <div>
      <h1 className="text-3xl font-bold mb-8">إحصائيات</h1>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-4">
        <Kpi label="Narrators" value={stats.narrators} />
        <Kpi label="Hadith" value={stats.hadiths} />
        <Kpi label="Chain Links" value={stats.chain_links} sub={`${matchRatePct.toFixed(0)}% matched`} />
        <Kpi label="Evaluations" value={stats.evaluations} />
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
        <Kpi label="Sahih (consensus)" value={stats.sahih_consensus} sub={`${sahihPct.toFixed(0)}% of corpus`} />
        <Kpi label="Reliable Narrators" value={stats.reliable_narrators} sub="score ≥ 0.75" />
        <Kpi label="Books" value={stats.books.filter(b => b.count > 0).length} />
        <Kpi label="Aliases" value={stats.aliases} />
      </div>

      <div className="grid gap-6 md:grid-cols-2 mb-6">
        <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-6">
          <h2 className="text-lg font-bold mb-4">Hadith Types</h2>
          <DonutLegend segments={hadithTypeSegments} />
        </div>

        <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-6">
          <h2 className="text-lg font-bold mb-4">Narrator Reliability</h2>
          <DonutLegend segments={reliabilitySegments} />
        </div>
      </div>

      <div className="grid gap-6 md:grid-cols-2 mb-6">
        <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-6">
          <h2 className="text-lg font-bold mb-4">Hadith per Book</h2>
          <div className="space-y-2">
            {stats.books.filter(b => b.count > 0).map((b) => (
              <BarRow key={b.title_en} label={b.title_en} count={b.count} max={maxBook} color="#d97706" />
            ))}
          </div>
        </div>

        <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-6">
          <h2 className="text-lg font-bold mb-4">Avg Chain Depth</h2>
          <div className="space-y-2">
            {stats.chain_depth.map((c) => (
              <BarRow
                key={c.title_en}
                label={c.title_en}
                count={Number(c.avg_depth.toFixed(1))}
                max={maxDepth}
                color="#0891b2"
                sub="narrators"
              />
            ))}
          </div>
        </div>
      </div>

      <div className="grid gap-6 md:grid-cols-2 mb-6">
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
          <h2 className="text-lg font-bold mb-4">Evaluation Ranks</h2>
          <div className="space-y-2">
            {stats.eval_ranks.map((r) => {
              const info = RANK_INFO[r.rank] || { label: r.rank, score: -1 };
              const color = info.score >= 0 ? `hsl(${hueFor(info.score)}, 60%, 45%)` : "hsl(240, 10%, 40%)";
              return (
                <div key={r.rank} className="flex items-center gap-3">
                  <span className="w-24 text-sm font-[family-name:var(--font-arabic)] text-neutral-300 truncate">{info.label}</span>
                  <div className="flex-1 bg-neutral-800 rounded-full h-6 overflow-hidden">
                    <div
                      className="h-full rounded-full flex items-center justify-end px-2"
                      style={{ width: `${(r.count / stats.eval_ranks[0].count) * 100}%`, backgroundColor: color }}
                    >
                      <span className="text-white text-xs font-[family-name:var(--font-geist)]">{r.count.toLocaleString()}</span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <div className="grid gap-6 md:grid-cols-2 mb-6">
        <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-6">
          <h2 className="text-lg font-bold mb-4">Most Prolific Narrators</h2>
          <div className="space-y-2">
            {stats.top_narrators.map((n) => {
              const score = n.reliability_score;
              const hue = score != null ? hueFor(score) : null;
              return (
                <div key={n.id} className="flex items-center gap-3">
                  <Link
                    href={`/narrator/${n.id}`}
                    className="w-40 text-sm truncate text-amber-500 hover:text-amber-400 font-[family-name:var(--font-arabic)]"
                  >
                    {n.name}
                  </Link>
                  <div className="flex-1 bg-neutral-800 rounded-full h-6 overflow-hidden">
                    <div
                      className="h-full rounded-full flex items-center justify-end px-2"
                      style={{
                        width: `${(n.hadith_count / maxTopNarrator) * 100}%`,
                        backgroundColor: hue != null ? `hsl(${hue}, 60%, 40%)` : "#525252",
                      }}
                    >
                      <span className="text-white text-xs font-[family-name:var(--font-geist)]">
                        {n.hadith_count.toLocaleString()}
                      </span>
                    </div>
                  </div>
                  {score != null && (
                    <span
                      className="text-xs font-[family-name:var(--font-geist)] w-10 text-right tabular-nums"
                      style={{ color: `hsl(${hue}, 70%, 70%)` }}
                    >
                      {(score * 100).toFixed(0)}%
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-6">
          <h2 className="text-lg font-bold mb-4">أكثر العلماء تقييمًا</h2>
          <div className="space-y-2">
            {stats.top_scholars.map((s) => (
              <div key={s.scholar} className="flex items-center gap-3">
                <span className="w-32 text-sm truncate text-neutral-300 font-[family-name:var(--font-arabic)]">{s.scholar}</span>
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
