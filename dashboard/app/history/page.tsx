"use client";
import { useCallback, useEffect, useState } from "react";
import { createClient } from "@/lib/supabase/client";

type Dictation = {
  id: string;
  created_at: string;
  text: string;
  duration_sec: number | null;
  source_app: string | null;
  mode: string | null;
  polished: boolean;
};

export default function HistoryPage() {
  const [rows, setRows] = useState<Dictation[]>([]);
  const [q, setQ] = useState("");
  const [mode, setMode] = useState("");
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    let query = createClient()
      .from("dictations")
      .select("*")
      .order("created_at", { ascending: false })
      .limit(200);
    if (q.trim()) query = query.ilike("text", `%${q.trim()}%`);
    if (mode) query = query.eq("mode", mode);
    const { data } = await query;
    setRows(data ?? []);
    setLoading(false);
  }, [q, mode]);

  useEffect(() => {
    const t = setTimeout(load, 250);
    return () => clearTimeout(t);
  }, [load]);

  async function copy(d: Dictation) {
    await navigator.clipboard.writeText(d.text);
    setCopied(d.id);
    setTimeout(() => setCopied(null), 1200);
  }

  const input =
    "rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-2 text-sm outline-none focus:border-violet-500";

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold">History</h1>
      <div className="flex flex-wrap gap-2">
        <input
          placeholder="Search dictations…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          className={`${input} flex-1 min-w-48`}
        />
        <select value={mode} onChange={(e) => setMode(e.target.value)} className={input}>
          <option value="">All modes</option>
          <option value="accurate">accurate</option>
          <option value="fast">fast</option>
          <option value="translate">translate</option>
        </select>
      </div>

      {loading && rows.length === 0 && <p className="text-sm text-zinc-600">Loading…</p>}
      {!loading && rows.length === 0 && (
        <p className="text-sm text-zinc-600">No dictations synced yet.</p>
      )}

      <ul className="space-y-2">
        {rows.map((d) => (
          <li key={d.id} className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-4">
            <p className="text-sm leading-relaxed">{d.text}</p>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-zinc-500">
              <span>{new Date(d.created_at).toLocaleString()}</span>
              {d.mode && (
                <span className="rounded-full bg-zinc-800 px-2 py-0.5">{d.mode}</span>
              )}
              {d.polished && (
                <span className="rounded-full bg-violet-500/15 px-2 py-0.5 text-violet-400">
                  polished
                </span>
              )}
              {d.duration_sec != null && <span>{d.duration_sec.toFixed(1)}s</span>}
              {d.source_app && <span>· {d.source_app.split(" ")[0]}</span>}
              <button
                onClick={() => copy(d)}
                className="ml-auto text-zinc-400 hover:text-zinc-200"
              >
                {copied === d.id ? "Copied ✓" : "Copy"}
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
