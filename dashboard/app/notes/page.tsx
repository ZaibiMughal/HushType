"use client";
import { useCallback, useEffect, useState } from "react";
import { createClient } from "@/lib/supabase/client";

type Note = {
  id: string;
  created_at: string;
  text: string;
  emotion: string;
  category: string;
  source_app: string | null;
  done: boolean;
};

const EMOTIONS = ["excited", "calm", "stressed", "frustrated", "neutral"];
const CATEGORIES = ["idea", "task", "reminder", "follow_up", "personal", "other"];
const TABS = ["open", "done", "all"] as const;

const EMOTION_BADGE: Record<string, string> = {
  excited: "bg-amber-500/15 text-amber-400",
  calm: "bg-sky-500/15 text-sky-400",
  stressed: "bg-orange-500/15 text-orange-400",
  frustrated: "bg-red-500/15 text-red-400",
  neutral: "bg-zinc-500/15 text-zinc-400",
};

function download(filename: string, content: string, type: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([content], { type }));
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}

export default function NotesPage() {
  const [notes, setNotes] = useState<Note[]>([]);
  const [q, setQ] = useState("");
  const [emotion, setEmotion] = useState("");
  const [category, setCategory] = useState("");
  const [tab, setTab] = useState<(typeof TABS)[number]>("open");
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    const supabase = createClient();
    let query = supabase
      .from("notes")
      .select("id, created_at, text, emotion, category, source_app, done")
      .order("created_at", { ascending: false })
      .limit(200);
    if (q.trim()) query = query.ilike("text", `%${q.trim()}%`);
    if (emotion) query = query.eq("emotion", emotion);
    if (category) query = query.eq("category", category);
    if (tab !== "all") query = query.eq("done", tab === "done");
    const { data } = await query;
    setNotes(data ?? []);
    setLoading(false);
  }, [q, emotion, category, tab]);

  useEffect(() => {
    const t = setTimeout(load, 250);
    return () => clearTimeout(t);
  }, [load]);

  // Live updates: a note dictated on the Mac appears without refreshing.
  useEffect(() => {
    const supabase = createClient();
    const channel = supabase
      .channel("notes-live")
      .on(
        "postgres_changes",
        { event: "*", schema: "public", table: "notes" },
        () => load()
      )
      .subscribe();
    return () => {
      supabase.removeChannel(channel);
    };
  }, [load]);

  async function toggleDone(n: Note) {
    setNotes((cur) => cur.map((x) => (x.id === n.id ? { ...x, done: !n.done } : x)));
    await createClient().from("notes").update({ done: !n.done }).eq("id", n.id);
    load();
  }

  async function saveEdit(id: string) {
    await createClient()
      .from("notes")
      .update({ text: draft, updated_at: new Date().toISOString() })
      .eq("id", id);
    setEditing(null);
    load();
  }

  async function remove(id: string) {
    if (!confirm("Delete this note?")) return;
    await createClient().from("notes").delete().eq("id", id);
    load();
  }

  async function exportNotes(format: "md" | "csv") {
    const { data } = await createClient()
      .from("notes")
      .select("created_at, text, emotion, category, done")
      .order("created_at", { ascending: false });
    const rows = data ?? [];
    if (format === "md") {
      const md = rows
        .map(
          (n) =>
            `- [${n.done ? "x" : " "}] **${new Date(n.created_at).toLocaleString()}** · ${n.category} · ${n.emotion}\n  ${n.text}`
        )
        .join("\n");
      download("hushtype-notes.md", `# HushType Notes\n\n${md}\n`, "text/markdown");
    } else {
      const esc = (s: string) => `"${String(s).replaceAll('"', '""')}"`;
      const csv = [
        "created_at,text,emotion,category,done",
        ...rows.map((n) =>
          [n.created_at, esc(n.text), n.emotion, n.category, n.done].join(",")
        ),
      ].join("\n");
      download("hushtype-notes.csv", csv, "text/csv");
    }
  }

  const select =
    "rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-2 text-sm outline-none focus:border-violet-500";

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <h1 className="text-lg font-semibold">Notes</h1>
        <div className="ml-auto flex gap-2 text-xs">
          <button onClick={() => exportNotes("md")} className="rounded-md border border-zinc-800 px-2 py-1 text-zinc-400 hover:text-zinc-200">
            Export MD
          </button>
          <button onClick={() => exportNotes("csv")} className="rounded-md border border-zinc-800 px-2 py-1 text-zinc-400 hover:text-zinc-200">
            Export CSV
          </button>
        </div>
      </div>

      <div className="flex gap-1 rounded-lg border border-zinc-800 bg-zinc-900/60 p-1 text-sm w-fit">
        {TABS.map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`rounded-md px-3 py-1 capitalize ${
              tab === t ? "bg-violet-600 text-white" : "text-zinc-400 hover:text-zinc-200"
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap gap-2">
        <input
          placeholder="Search notes…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          className={`${select} flex-1 min-w-48`}
        />
        <select value={emotion} onChange={(e) => setEmotion(e.target.value)} className={select}>
          <option value="">All emotions</option>
          {EMOTIONS.map((e) => (
            <option key={e}>{e}</option>
          ))}
        </select>
        <select value={category} onChange={(e) => setCategory(e.target.value)} className={select}>
          <option value="">All categories</option>
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {c.replace("_", "-")}
            </option>
          ))}
        </select>
      </div>

      {loading && <p className="text-sm text-zinc-600">Loading…</p>}
      {!loading && notes.length === 0 && (
        <p className="text-sm text-zinc-600">
          {tab === "open"
            ? "Inbox zero — nothing open. Say “note to self …” to add one."
            : "Nothing here yet."}
        </p>
      )}

      <ul className="space-y-2">
        {notes.map((n) => (
          <li
            key={n.id}
            className={`rounded-xl border border-zinc-800 bg-zinc-900/50 p-4 ${
              n.done ? "opacity-60" : ""
            }`}
          >
            {editing === n.id ? (
              <div className="space-y-2">
                <textarea
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  rows={3}
                  className="w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2 text-sm outline-none focus:border-violet-500"
                />
                <div className="flex gap-2">
                  <button onClick={() => saveEdit(n.id)} className="rounded-md bg-violet-600 px-3 py-1 text-xs hover:bg-violet-500">
                    Save
                  </button>
                  <button onClick={() => setEditing(null)} className="rounded-md border border-zinc-700 px-3 py-1 text-xs text-zinc-400">
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex gap-3">
                <input
                  type="checkbox"
                  checked={n.done}
                  onChange={() => toggleDone(n)}
                  title={n.done ? "Mark open" : "Mark done"}
                  className="mt-1 h-4 w-4 shrink-0 accent-violet-600"
                />
                <div className="min-w-0 flex-1">
                  <p className={`text-sm leading-relaxed ${n.done ? "line-through" : ""}`}>
                    {n.text}
                  </p>
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-zinc-500">
                    <span className={`rounded-full px-2 py-0.5 ${EMOTION_BADGE[n.emotion]}`}>
                      {n.emotion}
                    </span>
                    <span className="rounded-full bg-violet-500/15 px-2 py-0.5 text-violet-400">
                      {n.category.replace("_", "-")}
                    </span>
                    <span>{new Date(n.created_at).toLocaleString()}</span>
                    {n.source_app && <span>· {n.source_app.split(" ")[0]}</span>}
                    <span className="ml-auto flex gap-2">
                      <button
                        onClick={() => {
                          setEditing(n.id);
                          setDraft(n.text);
                        }}
                        className="text-zinc-400 hover:text-zinc-200"
                      >
                        Edit
                      </button>
                      <button onClick={() => remove(n.id)} className="text-red-400/80 hover:text-red-400">
                        Delete
                      </button>
                    </span>
                  </div>
                </div>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
