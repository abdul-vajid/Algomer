-- Algomer — initial schema (TDD §5, adapted for Supabase)
-- Money/qty are NUMERIC (never float, FR-X-002). Timestamps are TIMESTAMPTZ/UTC
-- (FR-X-003). User identity comes from Supabase Auth (auth.users); we mirror
-- profile/role into public.profiles. RLS policies live in 0002.
--
-- NOTE: Live-trading tables (exchange_accounts) are created but remain INERT
-- until live trading is explicitly approved. No order-placement logic exists.

-- ---------------------------------------------------------------------------
-- Enums
-- ---------------------------------------------------------------------------
create type strategy_status as enum ('draft', 'backtested', 'paper', 'live', 'disabled');
create type strategy_mode   as enum ('backtest', 'paper', 'live');
create type signal_type     as enum ('BUY', 'SELL', 'HOLD');
create type trade_side      as enum ('buy', 'sell');
create type account_kind    as enum ('backtest', 'paper', 'live');
create type exit_reason     as enum ('signal', 'stop_loss', 'take_profit', 'manual');
create type backtest_status as enum ('queued', 'running', 'done', 'failed');
create type user_role       as enum ('user', 'admin');

-- ---------------------------------------------------------------------------
-- Profiles (1:1 with auth.users) — holds role for RBAC (FR-AUTH-010)
-- ---------------------------------------------------------------------------
create table profiles (
  id          uuid primary key references auth.users (id) on delete cascade,
  email       text,
  role        user_role not null default 'user',
  timezone    text not null default 'UTC',
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

-- Auto-create a profile row when a new auth user signs up.
create or replace function handle_new_user()
returns trigger
language plpgsql
security definer set search_path = public
as $$
begin
  insert into public.profiles (id, email)
  values (new.id, new.email)
  on conflict (id) do nothing;
  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function handle_new_user();

-- Helper used by RLS policies to grant admins full read.
create or replace function is_admin()
returns boolean
language sql
stable security definer set search_path = public
as $$
  select exists (
    select 1 from public.profiles p
    where p.id = auth.uid() and p.role = 'admin'
  );
$$;

-- ---------------------------------------------------------------------------
-- Instruments
-- ---------------------------------------------------------------------------
create table symbols (
  id           serial primary key,
  canonical    text unique not null,         -- 'BTC/USDT'
  exchange     text not null default 'binance',
  exchange_sym text not null,                -- 'BTCUSDT'
  base         text not null,
  quote        text not null,
  active       boolean not null default true,
  created_at   timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- OHLCV (TDD §5.2) — native Postgres table (no TimescaleDB on Supabase).
-- Composite PK gives idempotent upsert (FR-MKT-004); BRIN index suits the
-- append-mostly, time-ordered access pattern. Partition by range later if
-- volume demands it.
-- ---------------------------------------------------------------------------
create table ohlcv (
  symbol_id  integer not null references symbols (id) on delete cascade,
  timeframe  text not null,                  -- '1m','5m','15m','1h','4h','1d'
  open_time  timestamptz not null,
  open       numeric not null,
  high       numeric not null,
  low        numeric not null,
  close      numeric not null,
  volume     numeric not null,
  primary key (symbol_id, timeframe, open_time)
);
create index ohlcv_time_brin on ohlcv using brin (open_time);

-- ---------------------------------------------------------------------------
-- Strategies (+ immutable version history, FR-STR-004)
-- ---------------------------------------------------------------------------
create table strategies (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references auth.users (id) on delete cascade,
  name        text not null,
  status      strategy_status not null default 'draft',
  mode        strategy_mode   not null default 'backtest',
  config      jsonb not null,                -- rules, params, sizing, SL/TP, symbols, timeframe
  version     integer not null default 1,
  enabled     boolean not null default false,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create index strategies_user_idx on strategies (user_id);

create table strategy_versions (
  id          uuid primary key default gen_random_uuid(),
  strategy_id uuid not null references strategies (id) on delete cascade,
  version     integer not null,
  config      jsonb not null,
  created_at  timestamptz not null default now(),
  unique (strategy_id, version)
);

-- ---------------------------------------------------------------------------
-- Signals (global per symbol/timeframe/rule; FR-SIG-005 idempotency)
-- ---------------------------------------------------------------------------
create table signals (
  id           bigint generated always as identity primary key,
  symbol_id    integer not null references symbols (id) on delete cascade,
  timeframe    text not null,
  rule         text not null,
  params       jsonb not null,
  signal       signal_type not null,
  confidence   smallint not null check (confidence between 0 and 100),
  candle_close timestamptz not null,
  created_at   timestamptz not null default now(),
  unique (symbol_id, timeframe, rule, candle_close)
);

-- ---------------------------------------------------------------------------
-- Backtests (full config snapshot for reproducibility, FR-BT-008/009)
-- ---------------------------------------------------------------------------
create table backtest_runs (
  id               uuid primary key default gen_random_uuid(),
  user_id          uuid not null references auth.users (id) on delete cascade,
  strategy_id      uuid references strategies (id) on delete set null,
  strategy_version integer,
  config_snapshot  jsonb not null,
  range_start      timestamptz not null,
  range_end        timestamptz not null,
  start_capital    numeric not null,
  fee_bps          numeric not null,
  slippage_bps     numeric not null,
  status           backtest_status not null default 'queued',
  metrics          jsonb,                    -- net_profit, win_rate, sharpe, max_dd, profit_factor...
  equity_curve     jsonb,                    -- [{t, equity}, ...] (small MVP form)
  error            text,
  created_at       timestamptz not null default now(),
  completed_at     timestamptz
);
create index backtest_user_idx on backtest_runs (user_id);

-- ---------------------------------------------------------------------------
-- Paper accounts + unified trade ledger (paper/backtest now; live later)
-- ---------------------------------------------------------------------------
create table paper_accounts (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid not null references auth.users (id) on delete cascade,
  strategy_id   uuid not null references strategies (id) on delete cascade,
  base_currency text not null default 'USDT',
  cash          numeric not null,
  equity        numeric not null,
  active        boolean not null default true,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);

create table trades (
  id           bigint generated always as identity primary key,
  account_kind account_kind not null,
  source_id    uuid,                          -- backtest_run.id or paper_account.id
  user_id      uuid not null references auth.users (id) on delete cascade,
  strategy_id  uuid references strategies (id) on delete set null,
  symbol_id    integer not null references symbols (id),
  side         trade_side not null,
  entry_time   timestamptz not null,
  entry_price  numeric not null,
  exit_time    timestamptz,
  exit_price   numeric,
  qty          numeric not null,
  fees         numeric not null default 0,
  pnl          numeric,                        -- realized; null while open
  exit_reason  exit_reason,
  created_at   timestamptz not null default now()
);
create index trades_user_idx on trades (user_id);
create index trades_strategy_idx on trades (strategy_id);

-- ---------------------------------------------------------------------------
-- Exchange accounts — DEFERRED / INERT until live trading is approved.
-- Secrets will be stored via Supabase Vault, never as plaintext columns
-- (TDD §9, FR-LT-006). No row should exist until live trading ships.
-- ---------------------------------------------------------------------------
create table exchange_accounts (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid not null references auth.users (id) on delete cascade,
  exchange      text not null default 'binance',
  vault_secret_id uuid,                        -- reference into supabase Vault
  label         text,
  created_at    timestamptz not null default now(),
  unique (user_id, exchange, label)
);

-- ---------------------------------------------------------------------------
-- Audit log — append-only (FR-X-001). No update/delete granted in 0002.
-- ---------------------------------------------------------------------------
create table audit_log (
  id          bigint generated always as identity primary key,
  user_id     uuid references auth.users (id) on delete set null,
  actor_role  text,
  action      text not null,
  target      text,
  ip          inet,
  metadata    jsonb,
  created_at  timestamptz not null default now()
);

-- keep updated_at fresh
create or replace function touch_updated_at()
returns trigger language plpgsql as $$
begin new.updated_at = now(); return new; end; $$;

create trigger trg_profiles_touch  before update on profiles
  for each row execute function touch_updated_at();
create trigger trg_strategies_touch before update on strategies
  for each row execute function touch_updated_at();
create trigger trg_paper_touch      before update on paper_accounts
  for each row execute function touch_updated_at();
