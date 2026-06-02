-- Algomer — discretionary leveraged paper positions taken from a Trade Plan.
-- Long/short, with leverage, isolated-margin P&L (max loss = margin). Virtual
-- money only — never touches an exchange.

create type position_dir as enum ('long', 'short');
create type position_status as enum ('open', 'closed');

create table positions (
  id           uuid primary key default gen_random_uuid(),
  user_id      uuid not null references auth.users (id) on delete cascade,
  symbol_id    integer not null references symbols (id),
  direction    position_dir not null,
  leverage     numeric not null default 1,
  entry_price  numeric not null,
  qty          numeric not null,          -- coins = notional / entry
  margin       numeric not null,          -- capital committed
  notional     numeric not null,          -- margin * leverage
  stop         numeric,
  target       numeric,
  liquidation  numeric,
  status       position_status not null default 'open',
  exit_price   numeric,
  pnl          numeric,
  return_pct   numeric,
  plan         jsonb,
  opened_at    timestamptz not null default now(),
  closed_at    timestamptz
);
create index positions_user_idx on positions (user_id, opened_at desc);

alter table positions enable row level security;
create policy "positions: owner all" on positions for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());
