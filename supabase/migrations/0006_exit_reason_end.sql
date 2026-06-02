-- Backtests with SL/TP mark a still-open position to the last close at the end
-- of the window; record that with a dedicated exit reason.
alter type exit_reason add value if not exists 'end';
