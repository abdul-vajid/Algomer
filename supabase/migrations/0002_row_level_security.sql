-- Algomer — Row-Level Security (TDD §9 RBAC, FR-AUTH-010)
--
-- Model:
--   * Market data (symbols, ohlcv, signals) is shared/read-only to any signed-in
--     user. Writes happen only from the backend using the SECRET key, which
--     bypasses RLS — so no write policy is needed for those tables.
--   * User-owned data (strategies, backtests, trades, paper accounts, profiles)
--     is visible/editable only by its owner (auth.uid() = user_id). Admins get
--     read access via is_admin().
--   * audit_log is append-only; users may read their own rows; only the backend
--     (secret key) inserts.

-- Enable RLS everywhere -----------------------------------------------------
alter table profiles          enable row level security;
alter table symbols           enable row level security;
alter table ohlcv             enable row level security;
alter table signals           enable row level security;
alter table strategies        enable row level security;
alter table strategy_versions enable row level security;
alter table backtest_runs     enable row level security;
alter table paper_accounts    enable row level security;
alter table trades            enable row level security;
alter table exchange_accounts enable row level security;
alter table audit_log         enable row level security;

-- Profiles ------------------------------------------------------------------
create policy "profiles: read own or admin"
  on profiles for select to authenticated
  using (id = auth.uid() or is_admin());

create policy "profiles: update own"
  on profiles for update to authenticated
  using (id = auth.uid()) with check (id = auth.uid());

-- Market data: read-only for authenticated users ----------------------------
create policy "symbols: read" on symbols for select to authenticated using (true);
create policy "ohlcv: read"   on ohlcv   for select to authenticated using (true);
create policy "signals: read" on signals for select to authenticated using (true);

-- Strategies ----------------------------------------------------------------
create policy "strategies: owner all"
  on strategies for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

create policy "strategies: admin read"
  on strategies for select to authenticated using (is_admin());

-- Strategy versions (own via parent strategy) -------------------------------
create policy "strategy_versions: owner read"
  on strategy_versions for select to authenticated
  using (exists (
    select 1 from strategies s
    where s.id = strategy_versions.strategy_id and s.user_id = auth.uid()
  ) or is_admin());

create policy "strategy_versions: owner insert"
  on strategy_versions for insert to authenticated
  with check (exists (
    select 1 from strategies s
    where s.id = strategy_versions.strategy_id and s.user_id = auth.uid()
  ));

-- Backtests -----------------------------------------------------------------
create policy "backtests: owner all"
  on backtest_runs for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "backtests: admin read"
  on backtest_runs for select to authenticated using (is_admin());

-- Paper accounts ------------------------------------------------------------
create policy "paper: owner all"
  on paper_accounts for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

-- Trades --------------------------------------------------------------------
create policy "trades: owner read"
  on trades for select to authenticated
  using (user_id = auth.uid() or is_admin());
-- Trades are written by the backend (secret key, bypasses RLS); no user
-- insert/update policy on purpose — users never hand-edit their ledger.

-- Exchange accounts (inert until live) --------------------------------------
create policy "exchange_accounts: owner all"
  on exchange_accounts for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

-- Audit log: read own only; inserts come from backend (secret key) ----------
create policy "audit: read own or admin"
  on audit_log for select to authenticated
  using (user_id = auth.uid() or is_admin());
