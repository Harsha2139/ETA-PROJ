-- Run this ONCE in Supabase: Dashboard -> SQL Editor -> New query -> paste -> Run
create table if not exists public.state (
  sid     text        not null,
  key     text        not null,
  value   jsonb       not null,
  updated timestamptz not null default now(),
  primary key (sid, key)
);

-- Lock the table: only your server (secret key) can use it. The public "anon" key is blocked.
alter table public.state enable row level security;
revoke all on public.state from anon, authenticated;
