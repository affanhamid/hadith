"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";

interface ChainNarrator {
  position: number;
  raw_name: string;
  narrator_id: number | null;
  similarity: number | null;
  full_name_ar: string | null;
  kunyah: string | null;
  tabaqah: number | null;
  death_year_ah: number | null;
}

interface HadithDetail {
  id: number;
  hadith_no: string;
  book_en: string;
  book_ar: string;
  chapter: string;
  text_ar: string;
  text_en: string;
  chain: ChainNarrator[];
}

export default function HadithPage() {
  const params = useParams();
  const [hadith, setHadith] = useState<HadithDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch(`/api/hadiths/${params.id}`)
      .then((r) => r.json())
      .then((data) => { setHadith(data); setLoading(false); });
  }, [params.id]);

  if (loading) return <div className="text-center py-12 text-neutral-500">Loading...</div>;
  if (!hadith) return <div className="text-center py-12 text-red-500">Not found</div>;

  return (
    <div>
      <Link href="/hadith" className="text-neutral-500 hover:text-neutral-300 text-sm font-[family-name:var(--font-geist)] mb-4 inline-block">
        &larr; Back to hadith list
      </Link>

      <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-6 mb-6">
        <div className="flex items-center gap-3 mb-4 font-[family-name:var(--font-geist)] text-xs text-neutral-500">
          <span className="px-2 py-1 bg-amber-900/30 text-amber-500 rounded border border-amber-800">{hadith.book_en}</span>
          <span>Hadith #{hadith.hadith_no}</span>
          <span className="font-[family-name:var(--font-arabic)]">{hadith.chapter}</span>
        </div>
        <p className="text-neutral-200 leading-loose text-lg">{hadith.text_ar}</p>
        {hadith.text_en && (
          <p className="mt-4 pt-4 border-t border-neutral-800 text-neutral-400 font-[family-name:var(--font-geist)] text-sm leading-relaxed" dir="ltr">{hadith.text_en}</p>
        )}
      </div>

      <div className="bg-neutral-900 rounded-xl border border-neutral-800 p-6">
        <h2 className="text-lg font-bold mb-4">
          سلسلة الإسناد
          <span className="text-sm font-normal text-neutral-500 font-[family-name:var(--font-geist)] mr-2">({hadith.chain.length} narrators)</span>
        </h2>

        <div className="flex flex-col gap-1">
          {hadith.chain.map((c, i) => (
            <div key={i} className="flex items-center gap-3">
              <div className="flex flex-col items-center w-8">
                <div className={`w-3 h-3 rounded-full ${c.narrator_id ? "bg-amber-500" : "bg-neutral-600"}`} />
                {i < hadith.chain.length - 1 && <div className="w-0.5 h-8 bg-neutral-700" />}
              </div>
              <div className="flex-1 py-2">
                {c.narrator_id ? (
                  <Link href={`/narrator/${c.narrator_id}`} className="text-amber-500 hover:text-amber-400 font-semibold">
                    {c.full_name_ar}
                  </Link>
                ) : (
                  <span className="text-neutral-400">{c.raw_name || "Unknown"}</span>
                )}
                <div className="flex gap-2 mt-0.5 font-[family-name:var(--font-geist)] text-xs text-neutral-600">
                  {c.tabaqah && <span>T{c.tabaqah}</span>}
                  {c.death_year_ah && <span>d.{c.death_year_ah} AH</span>}
                  {c.kunyah && <span className="font-[family-name:var(--font-arabic)]">{c.kunyah}</span>}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
