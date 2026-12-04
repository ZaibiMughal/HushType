import { createClient } from "@/lib/supabase/server";

const EMOTION_COLORS: Record<string, string> = {
  excited: "bg-amber-500",
  calm: "bg-sky-500",
  stressed: "bg-orange-600",
  frustrated: "bg-red-500",
  neutral: "bg-zinc-500",
};

type Daily = { day: string; c: number; words: number };
type Stats = {
  notes: number;
  open_tasks: number;
  dictations: number;
  words: number;
  emotions: Record<string, number>;
  categories: Record<string, number>;
  daily: Daily[];
  hourly: { hr: number; c: number }[];
  emotion_daily: { day: string; emotion: string; c: number }[];
};

function streakOf(daily: Daily[]): number {
  const days = new Set(daily.filter((d) => d.c > 0).map((d) => d.day));
  let streak = 0;
  const cursor = new Date();
  for (;;) {
    const key = cursor.toISOString().slice(0, 10);
    if (days.has(key)) {
      streak++;
      cursor.setDate(cursor.getDate() - 1);
    } else if (streak === 0 && key === new Date().toISOString().slice(0, 10)) {
      // today has nothing yet; a streak can still be alive from yesterday
      cursor.setDate(cursor.getDate() - 1);
    } else {
      break;
    }
  }
  return streak;
}

function Tile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-4">
      <p className="text-xs uppercase tracking-wide text-zinc-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
      {hint && <p className="text-xs text-zinc-500">{hint}</p>}
    </div>
  );
}

function Bars({
  title,
  data,
  colors,
}: {
  title: string;
  data: Record<string, number>;
  colors?: Record<string, string>;
}) {
  const entries = Object.entries(data).sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...entries.map(([, v]) => v));
  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-4">
      <p className="mb-3 text-sm font-medium text-zinc-300">{title}</p>
      {entries.length === 0 && <p className="text-sm text-zinc-600">No notes yet</p>}
      <div className="space-y-2">
        {entries.map(([k, v]) => (
          <div key={k} className="flex items-center gap-2 text-sm">
            <span className="w-24 shrink-0 text-zinc-400">{k.replace("_", "-")}</span>
            <div className="h-2 flex-1 rounded-full bg-zinc-800">
              <div
                className={`h-2 rounded-full ${colors?.[k] ?? "bg-violet-500"}`}
                style={{ width: `${(v / max) * 100}%` }}
              />
            </div>
            <span className="w-6 text-right text-zinc-500">{v}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default async function Overview() {
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("stats_summary");
  if (error) {
    return <p className="text-red-400">Failed to load stats: {error.message}</p>;
  }
  const stats = data as Stats;
  const minutesSaved = Math.round(stats.words / 45 - stats.words / 220);
  const maxDaily = Math.max(1, ...stats.daily.map((d) => d.c));
  const streak = streakOf(stats.daily);
  const hours = Array.from({ length: 24 }, (_, h) => ({
    hr: h,
    c: stats.hourly.find((x) => x.hr === h)?.c ?? 0,
  }));
  const maxHour = Math.max(1, ...hours.map((h) => h.c));

  // emotion trend: per day, proportional stacked bar
  const trendDays = [...new Set(stats.emotion_daily.map((e) => e.day))].sort();
  const trend = trendDays.map((day) => {
    const rows = stats.emotion_daily.filter((e) => e.day === day);
    const total = rows.reduce((s, r) => s + r.c, 0);
    return { day, total, rows };
  });

  return (
    <div className="space-y-6">
      <h1 className="text-lg font-semibold">Overview</h1>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <Tile label="Words dictated" value={stats.words.toLocaleString()} />
        <Tile label="Dictations" value={stats.dictations.toLocaleString()} />
        <Tile label="Notes" value={stats.notes.toLocaleString()} />
        <Tile label="Open tasks" value={stats.open_tasks.toLocaleString()} hint="notes › open" />
        <Tile label="Streak" value={`${streak}d`} hint="days in a row" />
        <Tile
          label="Time saved"
          value={`${Math.max(0, minutesSaved)} min`}
          hint="vs typing at 45 wpm"
        />
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <Bars title="Notes by emotion" data={stats.emotions} colors={EMOTION_COLORS} />
        <Bars title="Notes by category" data={stats.categories} />
      </div>

      <div className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-4">
        <p className="mb-3 text-sm font-medium text-zinc-300">Dictations · last 30 days</p>
        {stats.daily.length === 0 ? (
          <p className="text-sm text-zinc-600">Nothing yet — hold Right-Option and speak.</p>
        ) : (
          <div className="flex h-24 items-end gap-1">
            {stats.daily.map((d) => (
              <div
                key={d.day}
                title={`${d.day}: ${d.c} dictations · ${d.words} words`}
                className="flex-1 rounded-t bg-violet-600/80"
                style={{ height: `${(d.c / maxDaily) * 100}%`, minHeight: 3 }}
              />
            ))}
          </div>
        )}
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-4">
          <p className="mb-3 text-sm font-medium text-zinc-300">
            When you dictate <span className="text-zinc-500">(hour of day)</span>
          </p>
          <div className="flex h-16 items-end gap-0.5">
            {hours.map((h) => (
              <div
                key={h.hr}
                title={`${h.hr}:00 — ${h.c}`}
                className="flex-1 rounded-t bg-violet-500"
                style={{
                  height: `${(h.c / maxHour) * 100}%`,
                  minHeight: 2,
                  opacity: h.c === 0 ? 0.15 : 0.4 + 0.6 * (h.c / maxHour),
                }}
              />
            ))}
          </div>
          <div className="mt-1 flex justify-between text-[10px] text-zinc-600">
            <span>12am</span>
            <span>6am</span>
            <span>12pm</span>
            <span>6pm</span>
            <span>11pm</span>
          </div>
        </div>

        <div className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-4">
          <p className="mb-3 text-sm font-medium text-zinc-300">
            Mood trend <span className="text-zinc-500">(notes · last 30 days)</span>
          </p>
          {trend.length === 0 ? (
            <p className="text-sm text-zinc-600">No notes yet</p>
          ) : (
            <div className="flex h-16 items-end gap-1">
              {trend.map((t) => (
                <div key={t.day} title={t.day} className="flex flex-1 flex-col-reverse gap-px">
                  {t.rows.map((r) => (
                    <div
                      key={r.emotion}
                      title={`${t.day}: ${r.emotion} ×${r.c}`}
                      className={`w-full ${EMOTION_COLORS[r.emotion]} rounded-sm`}
                      style={{ height: `${Math.max(6, (r.c / Math.max(1, t.total)) * 56)}px` }}
                    />
                  ))}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
