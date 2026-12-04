# HushType dashboard (optional)

A small Next.js app that shows dictations, notes and the dictionary synced
from HushType's optional cloud sync. Set up the Supabase project first
(see "Optional: cloud sync and web dashboard" in the main README and
`supabase/schema.sql`).

```bash
npm install
NEXT_PUBLIC_SUPABASE_URL=https://YOUR-PROJECT.supabase.co \
NEXT_PUBLIC_SUPABASE_ANON_KEY=your-anon-key \
npm run dev
```

Only the public anon key belongs here. Never put the service_role key in the
dashboard or in any environment variable it can read.

Next.js 16 has breaking changes from older versions (auth gating lives in
`proxy.ts`). See `AGENTS.md`.
