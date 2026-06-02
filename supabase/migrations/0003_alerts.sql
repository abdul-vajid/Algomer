-- Algomer — price/signal alerts + notification events (the "beyond TradingView"
-- layer: a server-side engine watches the market and notifies the user).

create type alert_kind as enum ('signal', 'rsi', 'price');

create table alerts (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid not null references auth.users (id) on delete cascade,
  symbol_id     integer not null references symbols (id) on delete cascade,
  timeframe     text not null default '1h',
  kind          alert_kind not null,
  config        jsonb not null,          -- {rule,side} | {period,op,value} | {op,value}
  note          text,
  enabled       boolean not null default true,
  last_ref      text,                    -- dedup: candle_close iso, or '0'/'1' price state
  last_fired_at timestamptz,
  created_at    timestamptz not null default now()
);
create index alerts_user_idx on alerts (user_id);
create index alerts_enabled_idx on alerts (enabled) where enabled;

create table alert_events (
  id           bigint generated always as identity primary key,
  alert_id     uuid references alerts (id) on delete cascade,
  user_id      uuid not null references auth.users (id) on delete cascade,
  symbol_id    integer references symbols (id),
  message      text not null,
  meta         jsonb,
  read         boolean not null default false,
  triggered_at timestamptz not null default now()
);
create index alert_events_user_idx on alert_events (user_id, triggered_at desc);

-- RLS: owner-scoped. Events are inserted by the backend (secret key, bypasses RLS).
alter table alerts enable row level security;
alter table alert_events enable row level security;

create policy "alerts: owner all" on alerts for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

create policy "alert_events: owner read" on alert_events for select to authenticated
  using (user_id = auth.uid());
create policy "alert_events: owner update" on alert_events for update to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());
