import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Link from "next/link";
import "./globals.css";
import { createClient } from "@/lib/supabase/server";
import SignOutButton from "@/components/signout";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "HushType",
  description: "Your dictation, notes, and dictionary — everywhere.",
};

const NAV = [
  { href: "/", label: "Overview" },
  { href: "/notes", label: "Notes" },
  { href: "/history", label: "History" },
  { href: "/dictionary", label: "Dictionary" },
  { href: "/search", label: "Search" },
];

export default async function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  return (
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable}`}>
      <body className="min-h-screen bg-zinc-950 font-sans text-zinc-100 antialiased">
        <header className="border-b border-zinc-800">
          <div className="mx-auto flex max-w-5xl items-center gap-6 px-4 py-3">
            <Link href="/" className="flex items-center gap-2 font-semibold">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-b from-violet-500 to-purple-600 text-sm">
                🎙
              </span>
              HushType
            </Link>
            {user && (
              <nav className="flex gap-1 text-sm">
                {NAV.map((n) => (
                  <Link
                    key={n.href}
                    href={n.href}
                    className="rounded-md px-3 py-1.5 text-zinc-400 transition hover:bg-zinc-900 hover:text-zinc-100"
                  >
                    {n.label}
                  </Link>
                ))}
              </nav>
            )}
            <div className="ml-auto">{user && <SignOutButton />}</div>
          </div>
        </header>
        <main className="mx-auto max-w-5xl px-4 py-8">{children}</main>
      </body>
    </html>
  );
}
