# Phase 3: Logic Engine - Context

**Gathered:** 2026-04-23
**Status:** Ready for planning

<domain>
## Phase Boundary

Regime classifier, ML ensemble with DTW transfer learning, all three trading strategies (ORB, B&R, Sentiment-Driven Momentum), and a staged signal queue with Telegram-based Mode 1 confirmation. No signal executes without explicit operator confirmation. IBKR execution, LLM narration, and audit log are Phase 4/5 concerns.

</domain>

<decisions>
## Implementation Decisions

### Regime Classification Thresholds
- ATR percentile cutoff: **>80th percentile** (vs 252-day window) = High-Volatility regime
- Ljung-Box p-value cutoff: **p < 0.05** = Trending (Bullish or Bearish); p ≥ 0.05 = Range-Bound
- VIX > 35 = Macro-Shock (locked by spec)
- Conflict resolution: **priority hierarchy** — Macro-Shock > High-Volatility > Trending-Bullish/Bearish > Range-Bound; more restrictive regime always wins
- Regime locked at session open using pre-market data; no intraday recalculation

### ML Feature Set
- Ensemble inputs: **Phase 1 preprocessed features** from `external_factors` table (Z-scored, ICA+Wavelet-denoised, VIF-pruned); no raw OHLCV re-processing in model layer
- Sentiment included: **composite per-ticker sentiment score** from `sentiment_signals` added as an input feature (not individual source scores)
- Sample window: **single-day (t) features** → predict MA_Diff on day t+1; no rolling window flattening
- Training trigger: **explicit `--train` flag** (`python -m apex.main --train`); session startup checks for a production model in MLflow and aborts if none found

### Telegram Confirmation UX
- Confirmation mechanism: **inline keyboard buttons** (✅ Confirm / ❌ Reject) on each signal message; handled via `CallbackQueryHandler` in python-telegram-bot
- Pre-market batch (9:25 AM ET): **one message per signal**, each with its own inline buttons; signals ranked by DA clearance score (lowest penalty first)
- Signal card fields: ticker, strategy type, regime state, entry/stop/target, position size ($), DA penalty score, expiry time (T+30 min)
- Expiry handling: bot **edits the message** to show ⏰ EXPIRED and disables inline buttons; writes `veto_decision=true`, `veto_reason='expired'` to `signal_log`; no separate alert sent

### MLflow + Model Storage
- Tracking mode: **file-based** (`MLFLOW_TRACKING_URI = data/mlruns/`); no server process; `mlflow ui` on demand for inspection
- Artifact location: `data/mlruns/` — alongside `data/apex.duckdb`; already covered by `.gitignore`
- Auto-rollback mechanic: tag underperforming run as `'retired'`; restore previous run tag to `'production'`; session startup always loads the `'production'`-tagged model
- Event-triggered retraining (MDL-07): check all three conditions at session open; if triggered, automatically run `--train` before proceeding; no APScheduler job needed

### Claude's Discretion
- Exact feature column names and VIF threshold used by Phase 1 preprocessing (read from `external_factors` schema at runtime)
- ORB 5-minute candle implementation details and volume window alignment
- DTW distance metric choice (standard Euclidean DTW vs other variants)
- Stacking meta-model regularisation parameters
- Exact Telegram message formatting (markdown layout, emoji choices beyond the spec'd fields)

</decisions>

<specifics>
## Specific Ideas

- No specific product references — standard quant conventions preferred
- Signal card must be readable on mobile (short, structured format)
- The `--train` flag should produce clear progress output so the operator knows training is happening and when it completes

</specifics>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/apex/infra/alerting.py`: `build_bot()`, `send_alert()`, `halt_event`, `create_scheduler()` — bot is already wired; needs `CallbackQueryHandler` added for inline button callbacks
- `src/apex/data/schema.py`: `signal_log` table already defined with all required Mode 1 fields (entry_price, stop_loss, target_price, da_penalty, veto_decision, operator_confirmed, etc.)
- `src/apex/sentiment/pipeline.py`: `collect_all_sentiment()` pattern — async orchestrator called once at session open from `run_session()` — same pattern for regime + signal staging
- `src/apex/config.py`: `get_tickers(cfg, role='target')` and `get_tickers(cfg, role='source')` — critical for DTW (source = AAPL/MSFT/GOOG, target = TSLA/NVDA/AMD/AVGO/META/ORCL)
- `src/apex/data/repository.py`: `ApexRepository` passed into all components — model layer should accept it for reading `external_factors` and writing `signal_log`

### Established Patterns
- All session components are async coroutines awaited inside `run_session()` in `main.py`
- Failures are logged only; they never abort the session (per Phase 2 pattern)
- `structlog` for structured JSON logging throughout
- Frozen dataclass for Settings — new secrets (e.g. MLFLOW_TRACKING_URI override) follow the same pattern in `config.py`

### Integration Points
- `run_session()` in `main.py` is where regime classification, model inference, strategy evaluation, and signal staging will be wired — after `collect_all_sentiment()`, before the final INFO alert
- `src/apex/models/` — empty; this is where `RegimeClassifier`, `EnsembleModel`, and `MLflowManager` land
- `src/apex/strategies/` — empty; ORB, B&R, and SDM strategy classes go here
- The Telegram bot instance (`bot_app`) is already running inside `run_session()`'s `async with` block — callback handlers must be registered on `bot_app` before `await bot_app.start()`

</code_context>

<deferred>
## Deferred Ideas

- None — discussion stayed within Phase 3 scope

</deferred>

---

*Phase: 03-logic-engine*
*Context gathered: 2026-04-23*
