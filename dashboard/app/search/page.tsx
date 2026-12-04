"use client";
import { useCallback, useEffect, useState } from "react";
import { createClient } from "@/lib/supabase/client";

type Hit = {
  id: string;
  created_at: string;
  text: string;
  kind: "note" | "dictation";
  extra: string;
};

export default function SearchPage() {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Hit[]>([]);
  const [searched, setSearched] = useState(false);

  const run = useCallback(async () => {
    const term = q.trim();
    if (!term) {
      setHits([]);
      setSearched(false);
      return;
    }
    const supabase = createClient();
    const [notes, dictations] = await Promise.all([
      supabase
        .from("notes")
        .select("id, created_at, text, emotion, category")
        .ilike("text", `%${term}%`)
        .order("created_at", { ascending: false })
        .limit(50),
      supabase
        .from("dictations")
        .select("id, created_at, text, mode")
        .ilike("text", `%${term}%`)
        .order("created_at", { ascending: false })
        .limit(50),
    ]);
    const merged: Hit[] = [
      ...(notes.data ?? []).map((n) => ({
        id: n.id,
        created_at: n.created_at,
        text: n.text,
        kind: "note" as const,
        extra: `${n.category.replace("_", "-")} · ${n.emotion}`,
      })),
      ...(dictations.data ?? []).map((d) => ({
        id: d.id,
        created_at: d.created_at,
        text: d.text,
        kind: "dictation" as const,
        extra: d.mode ?? "",
      })),
    ].sort((a, b) => b.created_at.localeCompare(a.created_at));
    setHits(merged);
    setSearched(true);
  }, [q]);

  useEffect(() => {
    const t = setTimeout(run, 300);
    return () => clearTimeout(t);
  }, [run]);

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold">Search everything</h1>
      <input
        autoFocus
        placeholder="Search notes and dictation history…"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm outline-none focus:border-violet-500"
      />
      {searched && hits.length === 0 && (
        <p className="text-sm text-zinc-600">No matches for “{q.trim()}”.</p>
      )}
      <ul className="space-y-2">
        {hits.map((h) => (
          <li key={`${h.kind}-${h.id}`} className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-4">
            <p className="text-sm leading-relaxed">{h.text}</p>
            <div className="mt-2 flex items-center gap-2 text-xs text-zinc-500">
              <span
                className={`rounded-full px-2 py-0.5 ${
                  h.kind === "note"
                    ? "bg-violet-500/15 text-violet-400"
                    : "bg-zinc-800 text-zinc-400"
                }`}
              >
                {h.kind}
              </span>
              {h.extra && <span>{h.extra}</span>}
              <span className="ml-auto">{new Date(h.created_at).toLocaleString()}</span>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
