# 20260810_0001 — Autonomous Quant Lab additive migration

Executed by `app.infrastructure.database.migrations.run_migrations` through the
SQLAlchemy metadata in `app.infrastructure.database.models`. It is additive and
preserves the existing screener/mobile tables.

New durable tables:

- `strategy_registry`, `model_registry`, `dataset_versions`
- `paper_accounts`, `paper_positions`, `paper_orders`, `paper_trade_outcomes`
- `strategy_signals`, `backtest_runs`, `backtest_trades`, `daily_nav`
- `research_results`, `agent_states`, `job_runs`, `sync_cursors`, `research_cache_records`, `audit_logs`
- `schema_migrations`

Uniqueness constraints protect strategy/model versions, definition hashes,
paper position identity, order idempotency, signal deduplication, and daily NAV.
Indexes are declared only for actual status, timeline, run and strategy queries.
