import type { Metadata } from "next";
import { Noto_Naskh_Arabic, Geist } from "next/font/google";
import "./globals.css";

const geist = Geist({
  variable: "--font-geist",
  subsets: ["latin"],
});

const notoArabic = Noto_Naskh_Arabic({
  variable: "--font-arabic",
  subsets: ["arabic"],
});

export const metadata: Metadata = {
  title: "Hadith Narrator Database",
  description: "Comprehensive database of hadith narrators from Tahdhib al-Kamal",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ar" dir="rtl" className={`${geist.variable} ${notoArabic.variable} h-full bg-neutral-950`}>
      <body className="min-h-full bg-neutral-950 text-neutral-100 font-[family-name:var(--font-arabic)]">
        <nav className="bg-neutral-900 border-b border-neutral-800 px-6 py-4">
          <div className="max-w-6xl mx-auto flex items-center justify-between">
            <a href="/" className="text-xl font-bold text-amber-500">تهذيب الكمال</a>
            <div className="flex gap-4 text-sm font-[family-name:var(--font-geist)]">
              <a href="/" className="text-neutral-400 hover:text-white">Narrators</a>
              <a href="/hadith" className="text-neutral-400 hover:text-white">Hadith</a>
              <a href="/stats" className="text-neutral-400 hover:text-white">Stats</a>
            </div>
          </div>
        </nav>
        <main className="max-w-6xl mx-auto px-6 py-8">{children}</main>
      </body>
    </html>
  );
}
