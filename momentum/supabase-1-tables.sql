-- Momentum: trades + results + bot access
-- Run ONCE in Supabase → SQL Editor → New query → Run  (same project as MyBrain). Safe to run again.
--
-- Who can do what:
--   you (logged in)  : add / edit / delete YOUR trades, read YOUR results
--   momentum bot     : read your trades, write your results. Nothing else (no MyBrain, lists, ideas, Locker).

-- 1. Your trades (typed on the Momentum page)
create table if not exists momentum_trades (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null default auth.uid() references auth.users on delete cascade,
  trade_date  date not null,
  stock       text not null check (stock = upper(stock) and stock !~ '\.NS$'),   -- NSE symbol, no .NS
  side        text not null check (side in ('BUY', 'SELL')),
  qty         numeric not null check (qty > 0),
  price       numeric not null check (price > 0),
  mode        text not null default 'Paper' check (mode in ('Paper', 'Real')),
  note        text not null default '',
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create index if not exists momentum_trades_user_date on momentum_trades (user_id, trade_date);

-- 2. Results written by the daily GitHub scan (signals, open trades + SL, closed trades, dashboard)
create table if not exists momentum_results (
  user_id     uuid primary key references auth.users on delete cascade,
  updated_ist text not null,
  data        jsonb not null,
  updated_at  timestamptz not null default now()
);

-- 3. Which login is the bot, and whose data it works for (filled by supabase-2-link-bot.sql)
create table if not exists momentum_bot (
  bot_id   uuid primary key references auth.users on delete cascade,
  owner_id uuid not null references auth.users on delete cascade
);
alter table momentum_bot enable row level security;      -- no policies = nobody can read it through the API
revoke all on momentum_bot from anon, authenticated;

-- "If the logged-in user is the bot, whose data is it allowed to touch?" (null for everyone else)
create or replace function momentum_owner() returns uuid
language sql stable security definer set search_path = public as $$
  select owner_id from momentum_bot where bot_id = auth.uid()
$$;
revoke all on function momentum_owner() from public, anon;
grant execute on function momentum_owner() to authenticated;

-- 4. API access + privacy locks
grant select, insert, update, delete on momentum_trades  to authenticated;
grant select, insert, update         on momentum_results to authenticated;
alter table momentum_trades  enable row level security;
alter table momentum_results enable row level security;

drop policy if exists "own trades"          on momentum_trades;
drop policy if exists "bot reads trades"    on momentum_trades;
drop policy if exists "own results"         on momentum_results;
drop policy if exists "bot reads results"   on momentum_results;
drop policy if exists "bot writes results"  on momentum_results;
drop policy if exists "bot updates results" on momentum_results;

create policy "own trades"          on momentum_trades  for all    using (auth.uid() = user_id) with check (auth.uid() = user_id);
create policy "bot reads trades"    on momentum_trades  for select using (user_id = momentum_owner());
create policy "own results"         on momentum_results for select using (auth.uid() = user_id);
create policy "bot reads results"   on momentum_results for select using (user_id = momentum_owner());
create policy "bot writes results"  on momentum_results for insert with check (user_id = momentum_owner());
create policy "bot updates results" on momentum_results for update using (user_id = momentum_owner()) with check (user_id = momentum_owner());

-- 5. Keep updated_at correct on every edit
create or replace function momentum_touch() returns trigger language plpgsql as $$
begin new.updated_at = now(); return new; end $$;
drop trigger if exists momentum_trades_touch  on momentum_trades;
drop trigger if exists momentum_results_touch on momentum_results;
create trigger momentum_trades_touch  before update on momentum_trades  for each row execute function momentum_touch();
create trigger momentum_results_touch before update on momentum_results for each row execute function momentum_touch();
