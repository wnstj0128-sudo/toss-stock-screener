# 20260819_0003 — PAPER Operations Quality

Additive V3 migration. No source market data or V2 history is dropped.

- Adds strategy horizon, data environment, candidate and risk lineage fields.
- Persists quote provider/timestamp/age and sell trigger details.
- Adds candidate decisions, future outcomes, risk evaluations, position snapshots and research queue.
- Adds lineage indexes for live order/position/outcome reads.
- Separates candidate scan (30–60s), candidate outcome (5–15s), position monitor
  (3–5s), PnL snapshot (10s), and watchdog (30s) schedules.
- Adds outcome quantity/net PnL so daily circuit breakers and market reviews use
  monetary PnL instead of summing percentages.
- Existing rows receive explicit conservative defaults. No historic row is
  relabelled as a validated REAL_MARKET end-to-end trade.
