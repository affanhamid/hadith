"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";

const API = "";

interface NarratorDetail {
  id: number;
  full_name_ar: string;
  full_name_en: string | null;
  kunyah: string | null;
  laqab: string | null;
  nisbah: string | null;
  birth_year_ah: number | null;
  death_year_ah: number | null;
  birth_place: string | null;
  death_place: string | null;
  tabaqah: number | null;
  gender: string;
  entry_type: string;
  bio_summary_ar: string | null;
  reliability_score: number | null;
  hadith_count: number;
  teachers: { id: number; name: string; narrator_id: number | null }[];
  students: { id: number; name: string; narrator_id: number | null }[];
  aliases: { id: number; alias: string }[];
  evaluations: { id: number; scholar: string; evaluation: string; type: string }[];
}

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
};

function RankBadge({ type }: { type: string }) {
  const info = RANK_INFO[type];
  if (!info) {
    return (
      <span className="inline-block px-2 py-0.5 text-xs rounded border bg-neutral-800 text-neutral-500 border-neutral-700">
        {type || "—"}
      </span>
    );
  }
  const hue = Math.round(info.score * 120);
  return (
    <span
      className="inline-block px-2 py-0.5 text-xs rounded border font-[family-name:var(--font-arabic)]"
      style={{
        backgroundColor: `hsl(${hue}, 55%, 20%)`,
        color: `hsl(${hue}, 70%, 75%)`,
        borderColor: `hsl(${hue}, 55%, 40%)`,
      }}
      title={`${info.label} — ${(info.score * 100).toFixed(0)}%`}
    >
      {info.label}
    </span>
  );
}

function ReliabilityBar({ score }: { score: number | null | undefined }) {
  if (score == null) {
    return <span className="text-neutral-500 text-sm font-[family-name:var(--font-geist)]">No evaluations scored</span>;
  }
  const pct = Math.round(score * 100);
  const hue = Math.round(score * 120);
  return (
    <div className="flex items-center gap-3">
      <div className="flex-1 max-w-xs h-2 bg-neutral-800 rounded-full overflow-hidden">
        <div
          className="h-full rounded-full transition-all"
          style={{ width: `${pct}%`, backgroundColor: `hsl(${hue}, 65%, 45%)` }}
        />
      </div>
      <span
        className="text-sm font-bold font-[family-name:var(--font-geist)]"
        style={{ color: `hsl(${hue}, 70%, 70%)` }}
      >
        {pct}%
      </span>
    </div>
  );
}

function Section({ title, children, count }: { title: string; children: React.ReactNode; count?: number }) {
  return (
    <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-6">
      <h2 className="text-lg font-bold mb-4 flex items-center gap-2">
        {title}
        {count !== undefined && (
          <span className="text-sm font-normal text-neutral-500 font-[family-name:var(--font-geist)]">({count})</span>
        )}
      </h2>
      {children}
    </div>
  );
}

export default function NarratorPage() {
  const params = useParams();
  const [narrator, setNarrator] = useState<NarratorDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch(`${API}/api/narrators/${params.id}`)
      .then((r) => r.json())
      .then((data) => {
        setNarrator(data);
        setLoading(false);
      });
  }, [params.id]);

  if (loading) return <div className="text-center py-12 text-neutral-500">Loading...</div>;
  if (!narrator) return <div className="text-center py-12 text-red-500">Narrator not found</div>;

  return (
    <div>
      <div className="flex items-center gap-4 mb-4">
        <Link href="/" className="text-neutral-500 hover:text-neutral-300 text-sm font-[family-name:var(--font-geist)]">
          &larr; Back to list
        </Link>
        <Link href={`/narrator/${params.id}/graph`} className="px-3 py-1 bg-amber-600 text-white text-sm rounded-lg hover:bg-amber-500 font-[family-name:var(--font-geist)]">
          View Network Graph
        </Link>
      </div>

      <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-6 mb-6">
        <div className="flex items-center justify-between mb-3">
          <h1 className="text-2xl font-bold text-amber-500">{narrator.full_name_ar}</h1>
          {narrator.hadith_count > 0 && (
            <span className="px-3 py-1 bg-neutral-800 rounded-lg text-neutral-400 text-sm font-[family-name:var(--font-geist)]">
              {narrator.hadith_count} hadith
            </span>
          )}
        </div>
        <div className="flex items-center gap-3 mb-4 font-[family-name:var(--font-geist)] text-sm">
          <span className="text-neutral-500">Reliability</span>
          <ReliabilityBar score={narrator.reliability_score} />
        </div>
        {narrator.bio_summary_ar && (
          <p className="text-neutral-400 mb-4 leading-relaxed">{narrator.bio_summary_ar}</p>
        )}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 font-[family-name:var(--font-geist)] text-sm">
          {narrator.kunyah && (
            <div>
              <span className="text-neutral-500">Kunyah</span>
              <p className="font-[family-name:var(--font-arabic)] text-lg text-neutral-200">{narrator.kunyah}</p>
            </div>
          )}
          {narrator.laqab && (
            <div>
              <span className="text-neutral-500">Laqab</span>
              <p className="font-[family-name:var(--font-arabic)] text-lg text-neutral-200">{narrator.laqab}</p>
            </div>
          )}
          {narrator.nisbah && (
            <div>
              <span className="text-neutral-500">Nisbah</span>
              <p className="font-[family-name:var(--font-arabic)] text-lg text-neutral-200">{narrator.nisbah}</p>
            </div>
          )}
          {narrator.death_year_ah && (
            <div>
              <span className="text-neutral-500">Death</span>
              <p className="text-lg text-neutral-200">{narrator.death_year_ah} AH</p>
            </div>
          )}
          {narrator.birth_year_ah && (
            <div>
              <span className="text-neutral-500">Birth</span>
              <p className="text-lg text-neutral-200">{narrator.birth_year_ah} AH</p>
            </div>
          )}
          {narrator.tabaqah && (
            <div>
              <span className="text-neutral-500">Tabaqah</span>
              <p className="text-lg text-neutral-200">{narrator.tabaqah}</p>
            </div>
          )}
          {narrator.death_place && (
            <div>
              <span className="text-neutral-500">Place</span>
              <p className="font-[family-name:var(--font-arabic)] text-lg text-neutral-200">{narrator.death_place}</p>
            </div>
          )}
        </div>
        {narrator.aliases.length > 0 && (
          <div className="mt-4 pt-4 border-t border-neutral-800">
            <span className="text-neutral-500 text-sm font-[family-name:var(--font-geist)]">Also known as: </span>
            <span className="text-neutral-300">{narrator.aliases.map((a) => a.alias).join("، ")}</span>
          </div>
        )}
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        {narrator.evaluations.length > 0 && (
          <div className="md:col-span-2">
            <Section title="الجرح والتعديل" count={narrator.evaluations.length}>
              <div className="space-y-3">
                {narrator.evaluations.map((e) => (
                  <div key={e.id} className="flex gap-3 items-start p-3 bg-neutral-800/50 rounded-lg">
                    <RankBadge type={e.type} />
                    <div>
                      <span className="font-semibold text-neutral-200">{e.scholar}:</span>{" "}
                      <span className="text-neutral-400">{e.evaluation}</span>
                    </div>
                  </div>
                ))}
              </div>
            </Section>
          </div>
        )}

        {narrator.teachers.length > 0 && (
          <Section title="شيوخه (روى عن)" count={narrator.teachers.length}>
            <div className="flex flex-wrap gap-2">
              {narrator.teachers.map((t) => (
                <span key={t.id} className="inline-block px-3 py-1 bg-neutral-800 rounded-lg text-sm border border-neutral-700 text-neutral-300">
                  {t.name}
                </span>
              ))}
            </div>
          </Section>
        )}

        {narrator.students.length > 0 && (
          <Section title="تلاميذه (روى عنه)" count={narrator.students.length}>
            <div className="flex flex-wrap gap-2">
              {narrator.students.map((s) => (
                <span key={s.id} className="inline-block px-3 py-1 bg-neutral-800 rounded-lg text-sm border border-neutral-700 text-neutral-300">
                  {s.name}
                </span>
              ))}
            </div>
          </Section>
        )}
      </div>
    </div>
  );
}
