-- Restaurant AI Update 7 — Postgres/Supabase schema (free tier, no card).
-- Run in Supabase SQL Editor. The app's local DB is SQLite with the same
-- tables; at deploy time set DATABASE_URL and use this schema so tenant
-- data survives host restarts. Keep Row Level Security ON and only the
-- server (service role / direct DATABASE_URL) may read/write: owners'
-- encrypted API keys and password hashes must never reach a browser.
create table if not exists owners(
  id bigint generated always as identity primary key,
  email text unique not null,
  password_hash text not null,
  role text not null default 'owner',
  restaurant_id text,
  failed_login_count int not null default 0,
  locked_until double precision not null default 0,
  created_at double precision not null
);
create table if not exists restaurants(
  id text primary key,
  owner_id bigint references owners(id),
  profile_json jsonb not null,
  menu_json jsonb not null default '[]',
  faqs_json jsonb not null default '[]',
  domains_json jsonb not null default '[]',
  widget_color text not null default '#1B5E20',
  enabled boolean not null default true,
  is_demo boolean not null default false,
  created_at double precision not null
);
create table if not exists api_keys(
  restaurant_id text primary key references restaurants(id),
  provider text not null,
  encrypted_key text not null,
  masked text not null,
  updated_at double precision not null
);
create table if not exists sessions(
  token_hash text primary key,
  owner_id bigint not null references owners(id),
  expires_at double precision not null
);
create table if not exists usage(
  restaurant_id text not null,
  kind text not null,
  count bigint not null default 0,
  primary key(restaurant_id, kind)
);
alter table owners enable row level security;
alter table restaurants enable row level security;
alter table api_keys enable row level security;
alter table sessions enable row level security;
alter table usage enable row level security;
-- No public policies on purpose: only the backend server connects.
