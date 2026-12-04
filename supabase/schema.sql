-- Optional cloud sync for HushType. Run once in the Supabase SQL editor.
--
-- Security model: one person per Supabase project.
--   * The Mac app writes with the service_role key (kept in
--     ~/.flowlocal/secrets.json, readable only by you). That key bypasses
--     row level security, so never share it or put it in the dashboard.
--   * The dashboard signs in with Supabase Auth and the public anon key.
--     Only users listed in public.owners can read or change anything, so a
--     stranger who manages to sign up still sees nothing. After creating
--     your login user, add it (see the end of this file), and also turn off
--     new sign ups in Authentication settings.

create table if not exists public.dictations (
  id           uuid primary key default gen_random_uuid(),
  created_at   timestamptz not null default now(),
  text         text not null,
  duration_sec real,
  source_app   text,
  mode         text,            -- accurate | fast | translate
  polished     boolean default false
);

create table if not exists public.notes (
  id           uuid primary key default gen_random_uuid(),
  created_at   timestamptz not null default now(),
  updated_at   timestamptz,
  text         text not null,
  raw_text     text,
  emotion      text,
  category     text,
  duration_sec real,
  source_app   text,
  done         boolean not null default false
);

create table if not exists public.dictionary (
  id         uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  term       text not null unique,
  source     text                -- mac | dashboard
);

create index if not exists dictations_created_at on public.dictations (created_at desc);
create index if not exists notes_created_at on public.notes (created_at desc);

alter table public.dictations enable row level security;
alter table public.notes      enable row level security;
alter table public.dictionary enable row level security;

-- Dashboard users allowed to see the data. Only the SQL editor and the
-- service_role key can change this table (RLS on, no policies).
create table if not exists public.owners (
  user_id uuid primary key references auth.users (id) on delete cascade
);
alter table public.owners enable row level security;

create or replace function public.is_owner() returns boolean
  language sql stable security definer set search_path = ''
  as $$ select exists (select 1 from public.owners where user_id = auth.uid()) $$;

-- Policies are combined with OR, so remove any older, looser ones first.
-- This also makes the file safe to run again.
drop policy if exists "owner reads and writes dictations" on public.dictations;
drop policy if exists "owners read and write dictations" on public.dictations;
drop policy if exists "owner reads and writes notes" on public.notes;
drop policy if exists "owners read and write notes" on public.notes;
drop policy if exists "owner reads and writes dictionary" on public.dictionary;
drop policy if exists "owners read and write dictionary" on public.dictionary;

create policy "owners read and write dictations" on public.dictations
  for all to authenticated using (public.is_owner()) with check (public.is_owner());
create policy "owners read and write notes" on public.notes
  for all to authenticated using (public.is_owner()) with check (public.is_owner());
create policy "owners read and write dictionary" on public.dictionary
  for all to authenticated using (public.is_owner()) with check (public.is_owner());

-- After creating your login user (Authentication, Users, Add user), run:
--   insert into public.owners (user_id)
--   select id from auth.users where email = 'you@example.com';
