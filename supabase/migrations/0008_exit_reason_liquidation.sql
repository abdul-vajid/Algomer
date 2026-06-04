-- Leveraged backtests can close a position via liquidation.
alter type exit_reason add value if not exists 'liquidation';
