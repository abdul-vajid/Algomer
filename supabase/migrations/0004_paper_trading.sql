-- Algomer — continuous paper trading: extra columns on paper_accounts so the
-- forward engine can size positions and dedup per candle.

alter table paper_accounts
  add column if not exists initial_capital numeric,
  add column if not exists last_processed  timestamptz;

-- backfill initial_capital for any existing rows
update paper_accounts set initial_capital = cash where initial_capital is null;

-- one active paper account per (user, strategy) keeps the model simple
create unique index if not exists paper_accounts_user_strategy_uidx
  on paper_accounts (user_id, strategy_id);
