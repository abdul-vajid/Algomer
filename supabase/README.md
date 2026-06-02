# Algomer — Supabase setup

This is the data + auth layer (TDD §5, §9). Schema and RLS live in
`migrations/`. Live-trading tables are present but **inert** — no order-placement
code exists, per the "no real money until confirmed" decision.

## One-time setup (you)

1. Create a project at [supabase.com](https://supabase.com).
2. **API keys** — Dashboard → Project Settings → **API Keys**:
   - copy the **Publishable** key (`sb_publishable_…`) → `SUPABASE_PUBLISHABLE_KEY`
   - create a **Secret** key (`sb_secret_…`) → `SUPABASE_SECRET_KEY`
   - (We do **not** use the legacy `anon` / `service_role` keys.)
3. **Connection string** — Dashboard → Project Settings → Database → copy the
   Session pooler URI → `DATABASE_URL`.
4. `cp .env.example .env` (repo root) and paste the three values in.

## Apply migrations

**Option A — Supabase CLI (recommended):**
```bash
brew install supabase/tap/supabase     # if needed
supabase link --project-ref <your-ref>
supabase db push                        # applies migrations/*.sql in order
```

**Option B — no CLI:** open Dashboard → SQL Editor and run
`0001_initial_schema.sql` then `0002_row_level_security.sql`.

## Verify

After applying, in SQL Editor:
```sql
select tablename, rowsecurity from pg_tables
where schemaname = 'public' order by tablename;
```
Every Algomer table should show `rowsecurity = true`.

## Security model (recap)

| Data | Who can read | Who writes |
|------|--------------|-----------|
| symbols / ohlcv / signals | any signed-in user (read-only) | backend (secret key) |
| strategies / backtests / trades / paper / profiles | the owner only (RLS) | the owner / backend |
| audit_log | own rows only | backend only |

The backend's **secret key bypasses RLS** — it is the only thing that ingests
market data and writes the trade ledger. The frontend uses the **publishable
key** and is always RLS-constrained.
