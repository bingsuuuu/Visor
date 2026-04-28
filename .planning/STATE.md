---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
current_plan: Not started
status: unknown
stopped_at: Completed 03-05-PLAN.md — signal queue, alerting, main.py Phase 3 integration complete
last_updated: "2026-04-28T03:34:48.023Z"
progress:
  total_phases: 4
  completed_phases: 3
  total_plans: 17
  completed_plans: 17
---

---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
current_plan: Not started
status: unknown
stopped_at: Completed 03-05-PLAN.md — signal queue, alerting, main.py Phase 3 integration complete
last_updated: "2026-04-28T03:17:49.766Z"
progress:
  total_phases: 4
  completed_phases: 3
  total_plans: 17
  completed_plans: 17
---

---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
current_plan: "03-01"
status: not_started
stopped_at: Completed 02-05-PLAN.md (sentiment pipeline orchestrator — all 8 sources wired, end-to-end pipeline complete)
last_updated: "2026-04-22T10:01:26Z"
progress:
  total_phases: 7
  completed_phases: 2
  total_plans: 12
  completed_plans: 12
---

# STATE.md — APEX

## Project Reference

See: .planning/PROJECT.md (updated 2026-04-03)

**Core value:** Consistent, rules-enforced capital preservation — the system is the discipline, and every layer of ML complexity exists to produce one clean output: trade or no trade, and at what size.
**Current focus:** Phase 1 — Data Infrastructure (in progress, plan 01 complete)

## Current Status

**Milestone:** v1.0 — Full build
**Active phase:** Phase 3 — Logic Engine (complete — all 5 plans done)
**Current Plan:** Not started
**Last action:** Completed 03-05 (signal queue, Mode 1 Telegram confirmation flow, run_session() Phase 3 wiring — REG-02 gate, DTW scalar, ORB intraday dispatch, composite sentiment feature injection)

## Phase Progress

| Phase | Status | Started | Completed |
|-------|--------|---------|-----------|
| 1. Data Infrastructure | Complete | 2026-04-06 | 2026-04-08 |
| 2. Sentiment Pipeline | Complete | 2026-04-22 | 2026-04-22 |
| 3. Logic Engine | Complete | 2026-04-22 | 2026-04-27 |
| 4. Intelligence Layer | Not started | - | - |
| 5. Safety Layer | Not started | - | - |
| 6. Web Dashboard | Not started | - | - |
| 7. Autonomous Unlock | Not started | - | - |

## Last Session

**Stopped at:** Completed 03-05-PLAN.md — signal queue, alerting, main.py Phase 3 integration complete
**Resume file:** None

## Next Action

Phase 3 complete. Run `/gsd:verify-work 3` or proceed to Phase 4 — Intelligence Layer.

## Accumulated Context

### Roadmap Evolution
- Phase 6 added: Web Dashboard (FastAPI + React) — inserted before Autonomous Unlock so system is fully observable before going autonomous
- Autonomous Unlock renumbered Phase 6 → Phase 7

## Decisions

- **[01-01]** Frozen dataclass for Settings ensures immutability; secrets cannot be accidentally mutated at runtime
- **[01-01]** All secret access centralised in Settings class — no direct os.environ calls outside config.py
- **[01-01]** config.yaml holds static operational config; .env holds runtime secrets — clean separation of concerns
- **[01-01]** src-layout (PEP 517) chosen for clean import isolation during development and packaging
- **[01-02]** SQL-92 types only (VARCHAR, TIMESTAMP, DOUBLE, BIGINT, BOOLEAN) ensures TimescaleDB migration is a connection-string swap
- **[01-02]** Single DuckDB connection per process (single-writer model) — all access routed through ApexRepository
- **[01-02]** INSERT OR IGNORE deduplication chosen over UPSERT to avoid unintentional overwrites of historical data
- **[01-02]** Repository pattern enforced — no raw conn.execute() outside schema.py and repository.py
- [Phase 01-03]: secrets.py re-exports Settings from config.py — single source of truth, no duplication
- [Phase 01-03]: halt_event is module-level asyncio.Event so any importer can check is_set() without coupling to the bot
- [Phase 01-03]: send_alert() swallows all Telegram exceptions — alert failures must never crash the main trading loop
- **[01-04]** Backoff resets only after clean stream.run() return — not on connection attempt — ensures doubling persists through rapid reconnects
- **[01-04]** asyncio.Queue pattern: all DuckDB writes from WebSocket callbacks go through queue drained by single consumer coroutine
- **[01-04]** yfinance_backfill uses one batched yf.download() call for all tickers — not a per-ticker loop
- [Phase 01-05]: Scaler fit-once-freeze: StandardScaler fitted on training window only; inference always uses load_scaler() + transform_features() to prevent data leakage
- [Phase 01-05]: ICA batch guard: ValueError raised when row count < 2 * n_components to prevent silent ICA failure on small inference batches
- [Phase 01-05]: All preprocessing functions are pure (copy-on-write) — no DataFrame mutation, enabling safe reuse in any context
- [Phase 01-06]: Fixed 252-day rolling window in walk_forward_windows — not expanding; sklearn TimeSeriesSplit explicitly avoided per INF-08
- [Phase 01-06]: PYTHONPATH=src added to Makefile — pip install -e . fails on Python 3.14 with setuptools.backends.legacy
- [Phase 01-07]: create_scheduler() is a pure factory — no scheduler.start() inside; caller owns lifecycle to avoid event loop coupling
- [Phase 01-07]: scheduler.shutdown(wait=False) placed before bot_app.stop() so APScheduler releases asyncio handles before event loop exits
- **[02-01]** FinBERT loaded as module-level singleton — model loads once on first call to get_finbert(), shared across all collectors
- **[02-01]** score_text() returns None for empty/whitespace input, never 0.0 as placeholder — distinguishes no-content from genuinely neutral
- **[02-01]** SentimentCollector Protocol uses runtime_checkable so isinstance() checks work at pipeline orchestration time
- **[02-01]** All Phase 2 API keys use os.environ.get() with empty-string default — collectors that don't use a source won't crash on missing env vars
- **[02-01]** get_company_name() fallback returns the symbol itself — collectors can always call it safely without None checks
- **[02-02]** FinnhubSocialCollector catches FinnhubAPIException before generic Exception � 403 logs as warning (not error), correct severity for paid-tier restriction
- **[02-02]** Social score uses Reddit bullishPercent sub-score (not overall aggregate) � Reddit provides the most data-rich sub-score in Finnhub response
- **[02-02]** No FinBERT call in FinnhubSocialCollector � endpoint provides pre-computed sentiment; raw_text is a description, not model input
- **[02-03]** StockTwits uses pre-labeled bull/bear counts (no FinBERT) — ratio formula (bull-bear)/total naturally produces [-1,1] score
- **[02-03]** RedditCollector raises ValueError at __init__ if credentials missing — fail-fast prevents silent None return on every collect() call
- **[02-03]** asyncpraw opened via single async with block wrapping all 4 subreddits — one session, minimal overhead, guaranteed cleanup
- **[02-03]** sub.new() break on first post older than 24h — reverse-chronological order means all subsequent posts are also stale
- **[02-04]** round(val, 6) in _add_spend prevents floating-point drift: 10 * 0.005 without rounding evaluates to 0.049999... allowing an 11th Grok call past the $0.05/day cap
- **[02-04]** GoogleTrendsCollector and FearGreedCollector use collect_delta()/collect_score() instead of collect() — intentionally NOT SentimentCollector Protocol, they write to trends_signals and macro_sentiment respectively
- [Phase 02-05]: Fear & Greed collected once per session (not per ticker) — written to macro_sentiment, gate flags returned in result dict for Phase 3 use
- [Phase 02-05]: Composite score NOT materialised in pipeline — Phase 3 queries sentiment_signals rows directly at decision time to allow re-weighting
- [Phase 02-05]: _build_collectors() guards tickers_list[0] access with empty-list check to prevent IndexError on empty watchlist
- [Phase 03-01]: Ljung-Box run on 30d RETURNS (pct_change) not price levels — non-stationary prices produce spurious autocorrelation
- [Phase 03-01]: update_signal_expired() WHERE operator_confirmed IS NULL prevents TOCTOU race with Telegram confirmation callback
- [Phase 03-01]: mlflow_tracking_uri uses Path(__file__) for absolute path — immune to CWD differences between CLI and scheduler
- [Phase 03-01]: da_penalty field is 0.0 stub in Phase 3; real DA scoring deferred to Phase 5
- [Phase 03-02]: _normalise_uri() converts bare Windows paths to file:/// URI — MLflow's URI scheme detector splits on ':' so C:\path produces scheme 'c' which MLflow rejects
- [Phase 03-02]: r2_walkforward metric = blending R² on held-out 20% set — consistent, reproducible baseline for R² promotion gate comparisons
- [Phase 03-02]: Blending weights clip negative R² to 0.0 before normalisation — negative base model R² should contribute zero weight, not a subtractive weight
- [Phase 03-02]: _ema_model is None by default, only initialised via train_ema_diff() — raises ValueError on predict_ema_diff() if untrained; no silent fallback
- [Phase 03-03]: Budget-aware floor redistribution: partitions free/floored sources, guaranteeing min_weight >= 0.05 after normalisation without naive floor-then-normalise compression
- [Phase 03-03]: DTW weights held in-memory per session, NOT persisted to DuckDB — re-derived from fresh 63-day close at each session open
- [Phase 03-03]: MDL-06 APScheduler monthly job deferred per CONTEXT.md locked decision — event-triggered recomputation at session open covers regime-shift-within-24h for Phase 3
- [Phase 03-04]: ORB volume gate bypassed (not blocked) when avg_5min_volume_20d=None — graceful degradation for missing intraday 5-min bar data in Phase 3
- [Phase 03-04]: B&R direction alignment enforced per regime: Trending-Bullish accepts only long; Trending-Bearish accepts only short; High-Volatility accepts both
- [Phase 03-04]: SDM None vs 0.0 distinction: absent/None source = invalid; 0.0 = valid neutral (no directional vote) — prevents neutral data from masquerading as consensus
- [Phase 03-04]: SDM degraded gate fires with da_penalty=0.10 rather than suppressing — preserves signal information for Phase 5 DA scoring to discount appropriately
- [Phase 03-05]: CallbackQueryHandler registered inside build_bot() before return — not after bot_app.start() — PTB v22 handler lifecycle requirement
- [Phase 03-05]: DTW scalar = mean(dtw_weights[ticker].values()) applied uniformly in pre-market loop and ORB intraday task; defaults to 1.0 when no DTW data available
- [Phase 03-05]: Composite sentiment score injected at inference time as features_df["composite_sentiment"] column, not materialised in DB — allows future re-weighting without schema changes
- [Phase 03-05]: _expire_signal checks get_signal_confirmed() before calling update_signal_expired(); update_signal_expired() has IS NULL guard as double TOCTOU protection
- [Phase 03-05]: Training aborts gracefully with "no feature data" when external_factors is empty — expected in Phase 3; Phase 4 data pipeline will populate it

## Performance Metrics

| Phase | Plan | Duration | Tasks | Files |
|-------|------|----------|-------|-------|
| 01 | 01 | 2min | 2 | 14 |
| 01 | 02 | 12min | 2 | 4 |

---
*Initialized: 2026-04-03*
*Last updated: 2026-04-06T15:00:00Z*
| Phase 01 P03 | 321s | 2 tasks | 5 files |
| 01 | 04 | 12min | 2 | 4 |
| Phase 01 P05 | 8 | 2 tasks | 2 files |
| Phase 01 P06 | 6min | 2 tasks | 6 files |
| Phase 01 P07 | 4min | 2 tasks | 3 files |
| 02 | 01 | 9min | 2 | 7 |
| 02 | 02 | 2min | 2 | 4 |
| 02 | 03 | 2min | 2 | 2 |
| Phase 02 P04 | 3min | 2 tasks | 3 files |
| Phase 02 P05 | 226s | 2 tasks | 3 files |
| Phase 03 P01 | 3min | 2 tasks | 8 files |
| Phase 03 P02 | 12min | 2 tasks | 5 files |
| Phase 03 P03 | 8min | 2 tasks | 4 files |
| Phase 03 P04 | 205s | 2 tasks | 8 files |
| Phase 03 P05 | multi-session | 3 tasks | 5 files |

