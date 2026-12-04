"use client";
import { useCallback, useEffect, useState } from "react";
import { createClient } from "@/lib/supabase/client";

type Term = { id: string; term: string; source: string; created_at: string };

export default function DictionaryPage() {
  const [terms, setTerms] = useState<Term[]>([]);
  const [newTerm, setNewTerm] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    const { data } = await createClient()
      .from("dictionary")
      .select("*")
      .order("term", { ascending: true });
    setTerms(data ?? []);
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    const t = newTerm.trim();
    if (!t) return;
    await createClient()
      .from("dictionary")
      .upsert({ term: t, source: "dashboard" }, { onConflict: "term" });
    setNewTerm("");
    load();
  }

  async function remove(id: string) {
    await createClient().from("dictionary").delete().eq("id", id);
    load();
  }

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold">Dictionary</h1>
      <p className="text-sm text-zinc-500">
        Names and terms Whisper should spell correctly. Changes reach your Mac
        within 5 minutes (or on next app launch).
      </p>
      <form onSubmit={add} className="flex gap-2">
        <input
          placeholder="Add a term — e.g. Priya, n8n, Kubernetes"
          value={newTerm}
          onChange={(e) => setNewTerm(e.target.value)}
          className="flex-1 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm outline-none focus:border-violet-500"
        />
        <button className="rounded-lg bg-violet-600 px-4 text-sm font-medium hover:bg-violet-500">
          Add
        </button>
      </form>

      {loading && <p className="text-sm text-zinc-600">Loading…</p>}
      {!loading && terms.length === 0 && (
        <p className="text-sm text-zinc-600">No terms yet.</p>
      )}

      <ul className="grid gap-2 sm:grid-cols-2">
        {terms.map((t) => (
          <li
            key={t.id}
            className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-900/50 px-3 py-2"
          >
            <span className="text-sm">{t.term}</span>
            <span className="flex items-center gap-3 text-xs text-zinc-500">
              {t.source}
              <button
                onClick={() => remove(t.id)}
                className="text-red-400/80 hover:text-red-400"
              >
                Remove
              </button>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
