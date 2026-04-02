# APEX — Autonomous Personal Execution Assistant

## What This Is

APEX is a personal algorithmic trading and analysis assistant for a solo operator based in Singapore. It enforces rules-based discipline, ML-derived signal generation, and an adversarial internal voice (Devil's Advocate) that challenges every trade before execution. The system operates in two modes: Mode 1 Advisory (operator confirms every trade) and Mode 2 Autonomous (locked until Phase 4 validated).

## Core Value

Consistent, rules-enforced capital preservation — the system is the discipline, and every layer of ML complexity exists to produce one clean output: trade or no trade, and at what size.

## Requirements

### Validated

(None yet — ship to validate)

### Active

**Phase 1 — Data & Infrastructure**
- [ ] DuckDB warehouse with Snowflake-schema (internal_factors, external_factors, sentiment_signals, trends_signals, macro_sentiment, signal_log tables)
- [ ] DB abstraction layer (INF-010) — all access through repository interface, standard SQL-92 only
- [ ] Alpaca WebSocket ingest (SIP feed, real-time US equity data)
- [ ] Historical data pipeline (Alpaca 5yr daily + yfinance backfill for pre-2020)
- [ ] Z-score normalisation pipeline (INF-003)
- [ ] ICA + Wavelet denoising pipeline (INF-004) — batch preprocessing only, not inference-time
- [ ] Multicollinearity Reduction Module via VIF + correlation thresholding (INF-005)
- [ ] Walk-forward backtesting harness — 252-day train, 63-day test, 21-day step, min 4 periods (INF-007)
- [ ] 8-source sentiment pipeline: Alpaca News + Finnhub news/social + StockTwits + Reddit PRAW + Grok x_search + Google Trends (pytrends-modern) + Fear & Greed (alternative.me); all text scored by FinBERT locally (INF-002)
- [ ] Secret management via python-dotenv with abstracted config interface (INF-009)
- [ ] Informational PDT counter display — Mode 1 only, no enforcement (INF-006)
- [ ] Telegram bot foundation — CRITICAL/WARNING/INFO alert tiers + /halt + /status (SAFE-007)
- [ ] Paper trading environment validated end-to-end

**Phase 2 — Logic Engine**
- [ ] Regime classifier — rule-based, 5 states: Trending-Bullish, Trending-Bearish, Range-Bound, High-Volatility, Macro-Shock (MDL-006) — built first, gates all regime-dependent logic
- [ ] Ensemble base: Random Forest, XGBoost, LightGBM, AdaBoost, Decision Tree (MDL-001)
- [ ] Stacking with linear meta-model (MDL-002) + Blending with held-out validation set (MDL-003)
- [ ] DTW Transfer Learning — 63-day rolling window, w_i = 1/d_i weight (MDL-004/005)
- [ ] MA_Diff and EMA_Diff smoothed prediction targets (primary + secondary)
- [ ] MLflow experiment versioning + monthly retraining pipeline with auto-rollback (MDL-007)
- [ ] DTW weight recomputation schedule — monthly + event-triggered on regime shift (MDL-008)
- [ ] Opening Range Breakout strategy — Trending regime only, volume confirmation 1.5× (STR-001)
- [ ] Break and Retest strategy — Trending + High-Volatility regimes (STR-002)
- [ ] Sentiment-Driven Momentum strategy — 4-of-5 directional sources gate, T+108 hard-kill (STR-003)
- [ ] Staged signal queue (OPS-001) — pre-session staging at 4–9:25 AM ET, Telegram intraday with 30-min window
- [ ] Optuna hyperparameter optimisation

**Phase 3 — Intelligence Layer**
- [ ] Claude Haiku / GPT-4o mini analyst agent via LangGraph — 3–5 sentence signal narration (LLM-001/002)
- [ ] Market event severity classification — Low/Medium/High/Halt (LLM-003)
- [ ] Sentiment alpha decay enforcement — T+60 advisory, T+108 hard-kill (LLM-004)
- [ ] LLM cost monitoring — $5/day hard cap, 24-hour response cache (LLM-005)
- [ ] IBKR integration — IB Gateway (headless) in Docker on persistent VPS, port 4001/4002
- [ ] Cloud deployment — persistent VPS (not serverless), FastAPI service
- [ ] TimescaleDB migration (one connection string swap via INF-010 abstraction)
- [ ] AWS Secrets Manager migration (one config change via INF-009 abstraction)

**Phase 4 — Safety Layer**
- [ ] Devil's Advocate adversarial agent — 4-component penalty score: source credibility (0–0.3) + counterfactual simulation (0–0.25) + crowding assessment (0–0.25) + regime fit (0–0.2) (SAFE-001)
- [ ] 0.6 veto threshold hardcoded (0.45 in Macro-Shock), 24-hour cooldown on config change (SAFE-002)
- [ ] Position sizing enforcement — (equity × 0.01) / (entry − stop), never overridable (SAFE-003)
- [ ] Amplitude zone filter — top/bottom 25%, relaxed to 35%/35% in low-vol ATR < 0.5% (SAFE-004)
- [ ] Algorithmic presence ceiling — 10% max contribution to any security's daily volume (SAFE-005)
- [ ] Full JSONL audit log — one entry per event, 2-year retention (SAFE-008)
- [ ] Daily circuit breaker — 3% loss halts all trading for the day (RISK-001)
- [ ] Correlation-based position limit — max 3 open positions with Pearson >0.7 (RISK-002)
- [ ] Sector concentration ceiling — 40% max in any single GICS sector (RISK-003)
- [ ] PDT enforcement gate — Mode 2 + Alpaca + sub-$25k accounts only (EXE-005)
- [ ] Mode 2 autonomous unlock gate — min 3 months paper, Sharpe >1.2, directional accuracy >52%
- [ ] Redis state management, Prometheus + Grafana observability

### Out of Scope

- HK Equities — deferred, moomoo available if needed in future
- Forex / Commodities trading — Phase 4+ via IBKR (macro signal inputs initially, not direct trading)
- Unusual Whales / dark pool prints — no viable free source; FINRA 2-week lag too stale; excluded permanently
- MFA-SVR model — 10–50× slower than XGBoost + DTW with no measurable R² ceiling to hit
- TWS GUI for IBKR — IB Gateway (headless) only; TWS incompatible with cloud/Docker deployment
- Serverless architecture — incompatible with IB Gateway persistent process requirement
- Benzinga Pro ($99/month) — identical feed free via Alpaca News API
- Polygon.io ($79/month) — replaced by Finnhub free tier
- X/Twitter direct API ($200+/month) — replaced by Grok x_search at ~$1.50/month
- RavenPack ($10K+/year) — institutional pricing, not viable

## Context

- **Operator:** Solo trader, Singapore-based
- **Timezone constraint:** US market = 9:30 PM–4:00 AM SGT. Live per-trade confirmation unsustainable. Solved via staged signal queue (OPS-001) — pre-session review at 9:25 PM SGT; intraday via Telegram 30-min window
- **Phase 1–2 environment:** Local development. DuckDB, python-dotenv, no cloud services required
- **Phase 3+ environment:** Persistent VPS (AWS EC2 t3.small or DigitalOcean Droplet). IB Gateway in Docker alongside FastAPI. Not serverless
- **PRD status:** v1.0 complete. Nothing built yet. Implementation starts at Phase 1

## Constraints

- **Risk (hardcoded):** 1% max risk per trade, 3% daily circuit breaker, 15% MDD system halt — never overridable
- **DA veto (hardcoded):** 0.6 threshold (0.45 Macro-Shock) — only adjustable via deliberate config with 24-hour cooldown
- **LLM cost:** $5/day hard cap; realistic spend ~$0.15/day (~$4.50/month combined)
- **Mode 2:** Locked until Phase 4 complete + 3-month paper validation. Never auto-starts on boot
- **DB:** Standard SQL-92 only in all production queries — no DuckDB-specific functions. Migration at Phase 3 = one connection string change
- **Sentiment gate:** 4 of 5 directional sources must agree for sentiment-driven entry (Google Trends + Fear & Greed are modifiers, not gate inputs)
- **Budget:** $0/month Phase 1–2, ~$20–30/month Phase 3+

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Alpaca as primary broker | REST + WebSocket, zero daemon, free real-time SIP feed, $0 commissions, fractional shares for precise sizing | — Pending |
| DuckDB (Phase 1–2) → TimescaleDB (Phase 3+) | DuckDB: zero config, columnar, ideal for backtesting. TimescaleDB: concurrent writes for live. Migration via INF-010 abstraction | — Pending |
| Two-LLM architecture: Grok (X signal only) + Haiku/GPT-4o mini (narration only) | Grok is the only viable route to real-time X data at ~$1.50/month. Haiku/GPT-4o mini for narration at ~$3/month. Non-overlapping jobs | — Pending |
| FinBERT local for all text sentiment scoring | Zero API cost, runs on VPS CPU, batch at session open (25–100 headlines, ~5–15s acceptable) | — Pending |
| XGBoost + DTW Transfer Voting as primary model | Achieves R²=0.248 — ASEF benchmark best. MFA-SVR excluded (10–50× slower, no measurable R² gain) | — Pending |
| MA_Diff as primary prediction target | ~0.985 entropy vs Close_Diff ~0.997. Lower entropy = 1–3% lower MDD without sacrificing return | — Pending |
| Regime classifier rule-based first (Phase 2), HMM deferred (Phase 3+) | Rule-based is prerequisite for strategy switching; HMM upgrade only if rule-based accuracy proves insufficient | — Pending |
| IB Gateway (headless) in Docker, persistent VPS — not serverless | IBKR requires persistent process. Serverless architectures incompatible. Docker restart policy: always | — Pending |
| Tradier removed — IBKR options chain covers put/call ratio + IV skew + volume/OI anomaly | One free connection (already paid for via IBKR) replaces two separate brokerage accounts | — Pending |
| Mode 1 Advisory as permanent default — Mode 2 locked until Phase 4 | Singapore timezone makes live per-trade confirmation unsustainable at night; staged queue + Telegram resolves this | — Pending |

---
*Last updated: 2026-04-03 after initialization*
