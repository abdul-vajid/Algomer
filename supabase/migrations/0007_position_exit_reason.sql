-- Record why a paper position closed (manual / stop_loss / take_profit / liquidation).
alter table positions add column if not exists exit_reason text;
