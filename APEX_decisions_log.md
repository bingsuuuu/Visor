# APEX — Decisions Log
_Last updated: v1.0 — implementation audit applied_

---

## Project Identity
- **Name:** APEX (Autonomous Personal Execution Assistant)
- **Type:** Personal autonomous trading and analysis assistant
- **Operator:** Solo trader, based in Singapore
- **Status:** PRD v1.0 complete. Phase 1 implementation not yet started.
- **Current PRD version:** v1.0

---

## Resolved Decisions

### Execution Layer
| Decision | Resolution |
|---|---|
| Primary broker | Alpaca (REST + WebSocket, zero local daemon, free real-time US equity data via SIP feed, $0 commissions) |
| Secondary broker | Interactive Brokers (options, futures, forex, commodities — Phase 3+) |
| Tertiary broker | moomoo (standby only, not active in initial build) |
| PDT rule | Applies to Alpaca accounts below $25k in Mode 2 autonomous only. In Mode 1 Advisory, informational display only — operator executes via their own broker. Rolling 5-day counter. PDT enforcement gate is a Phase 4 build item, not Phase 1. |
| IBKR deployment | IB Gateway (headless, not TWS) in Docker container on persistent VPS. Port 4001 (live) / 4002 (paper). Docker restart policy: always. Heartbeat monitor every 60 seconds. Not serverless — IB Gateway requires a persistent process. |

### Database
| Phase | Database | Reason |
|---|---|---|
| Phase 1–2 | DuckDB | In-process, columnar, zero config, ideal for backtesting and rolling aggregates |
| Phase 3+ | TimescaleDB | Concurrent real-time writes, time-series native, standard SQL |

**DB abstraction layer (INF-010):** All DB access routes through a Python repository interface from Phase 1. Standard SQL-92 only — no DuckDB-specific functions in production queries. Migration at Phase 3 = one connection string change. Zero strategy or signal code changes required.

### LLM / Intelligence Layer
**Two LLMs, two non-overlapping jobs:**

| LLM | Job | Cost |
|---|---|---|
| Grok 4.1 Fast + `x_search` | X/Twitter sentiment signal only. One call per ticker at session open. No narration, no order placement, no scoring. | ~$0.05/day |
| Claude Haiku 4.5 or GPT-4o mini | Signal narration only. 3–5 sentence plain-language narrative per trade signal. No trading functions, no sentiment scoring. | ~$0.10/day |

- **FinBERT** (ProsusAI/finbert, HuggingFace): All local sentiment scoring. Zero API cost. Runs on VPS CPU at session open, batch of 25–100 headlines. No LLM is used for sentiment scoring.
- **LangGraph:** Primary agent orchestration framework.
- **Hard daily LLM cost cap:** $5 USD. Realistic spend: ~$0.15/day (~$4.50/month combined).
- **FinGPT revisit trigger:** Signal volume exceeds 500/day or air-gapped deployment required.
- **Frontier model (Sonnet/GPT-4o) trigger:** Not used for routine tasks. Revisit if narration quality proves inadequate after 3 months live.

### Sentiment Architecture — 8 Sources Across 4 Layers

**Layer 1 — News (FinBERT-scored):**
- Alpaca News API (free, Benzinga-powered, included with Alpaca account — replaces standalone $99/month Benzinga Pro)
- Finnhub `company_news` and `news_sentiment` endpoints (free tier, 60 req/min — replaces $79/month Polygon.io)

**Layer 2 — Social:**
- StockTwits API (free, no auth for public data)
- Reddit PRAW (free, personal non-commercial use, 100 req/min OAuth; target: r/wallstreetbets, r/stocks, r/options, r/investing)
- Grok 4.1 Fast + `x_search` (~$0.05/day — only viable route to real-time X/Twitter data without a $200+/month X API subscription)

**Layer 3 — Retail Attention:**
- Google Trends via pytrends-modern (free, unofficial client — replaces archived pytrends lib; polled once at session open, 2-second delay between ticker requests, built-in retry/backoff)

**Layer 4 — Macro Overlay:**
- Fear & Greed Index via alternative.me (free JSON API, daily; Extreme Greed score >75 adds flat +0.05 to DA penalty; Extreme Fear <25 suppresses new bullish entries)

**Scoring:** All text (news + Reddit + StockTwits) scored by FinBERT locally. Grok returns a pre-synthesised X sentiment summary — not raw tweets.

**Sentiment entry gate (STR-003):** 4 of the 5 directional sentiment sources must agree before a sentiment-driven entry triggers (Alpaca News FinBERT, Finnhub social, StockTwits, Reddit PRAW, Grok x_search). Google Trends and Fear & Greed are weighted modifiers, not gate contributors. If fewer than 3 directional sources return a valid score on a given session, gate reduces to majority-of-available with a mandatory +0.10 DA penalty. Single-source conviction is never sufficient.

**Permanently excluded:**
- Benzinga Pro ($99/month — identical feed free via Alpaca)
- Polygon.io News ($79/month — replaced by Finnhub free)
- RavenPack ($10K+/year — institutional, not viable)
- X/Twitter direct API ($200+/month for 15,000 tweet reads — replaced by Grok x_search at ~$1.50/month)

### Model Stack
- **Primary:** XGBoost + DTW Transfer Voting (Transfer Voting achieves R²=0.248, ASEF benchmark best)
- **MFA-SVR:** Excluded. 10–50× slower training with no measurable R² ceiling to hit.
- **MFA-SVR revisit trigger:** Directional accuracy plateaus below 52% for 3 consecutive months despite retraining.
- **Experiment tracking:** MLflow from Phase 2. All model versions versioned. Auto-rollback if new model underperforms on first 21 live trading days.

### Regime Classifier (MDL-006)
Rule-based, 5 states. Built first in Phase 2 — gates all regime-dependent logic.

| State | Conditions |
|---|---|
| Trending-Bullish | VIX < 18, ATR percentile < 70th, positive autocorrelation, price above 20-day MA |
| Trending-Bearish | VIX < 18, ATR percentile < 70th, positive autocorrelation, price below 20-day MA |
| Range-Bound | VIX 15–25, ATR percentile < 50th, no significant autocorrelation (p > 0.05) |
| High-Volatility | VIX 25–35 or ATR percentile > 80th |
| Macro-Shock | VIX > 35 — DA veto lowered to 0.45, new positions frozen |

Inputs: VIX closing level, 20-day ATR percentile vs 252-day history, 30-day rolling return autocorrelation (Ljung-Box test). HMM-based detection deferred to Phase 3.

### Model Retraining (MDL-007)
- **Scheduled:** First Sunday of each month. Full retrain on 252-day rolling window. New model promoted only if walk-forward R² ≥ current production model.
- **Event-triggered:** Within 24 hours if: VIX > 30 for 3 consecutive days, regime shift persisting 5+ sessions, or rolling 21-day directional accuracy < 50%.
- **Rollback:** Previous production model retained in MLflow. Auto-rollback if new model underperforms in first 21 live trading days.

### DTW Recomputation (MDL-008)
- Full recomputation monthly, aligned with retraining.
- Targeted recomputation within 24 hours on regime shift for affected tickers.
- 63-day rolling window. Minimum weight floor: 0.05.

### Autonomy Model
| Mode | Status | Conditions |
|---|---|---|
| Mode 1 — Advisory | **Default, always** | APEX surfaces signals, sizes positions, stages for review — operator confirms every trade |
| Mode 2 — Autonomous | Locked until Phase 4 validated | Min 3 months paper trading, Sharpe >1.2, directional accuracy >52%. Must be enabled manually per session. Never auto-starts on boot. |

### Singapore Timezone Operational Model (OPS-001)
US market = 9:30 PM–4:00 AM SGT. Per-trade live confirmation is not sustainable.

- **Pre-session staging (4:00–9:25 AM ET = 4:00–9:25 PM SGT):** APEX runs pre-market analysis. All qualifying signals staged with full context (entry, stop, target, position size, DA score, LLM narrative). Operator reviews at 9:25 PM SGT before session opens.
- **Signal display:** Ranked by DA clearance score (lowest penalty first). No hard cap on staged signal count — operator decides how many to act on. Real risk governors are the 1% risk-per-trade rule and the 3% circuit breaker, not a UI cap.
- **Intraday signals:** Routed via Telegram with 30-minute confirmation window. Expired signals are discarded and logged — never auto-executed under any circumstances.
- **Kill switch:** Telegram `/halt` suspends all signals instantly. `/status` returns positions, P&L, active mode. Available 24/7.

### Walk-Forward Validation (INF-007)
- Training window: 252 trading days
- Test window: 63 trading days
- Step size: 21 trading days
- Minimum 4 test periods before live deployment
- Results reported as aggregate across all test windows — no cherry-picking

### Historical Data (INF-008)
- Alpaca SIP feed: 5+ years daily OHLCV, 2 years intraday 1-minute (free)
- yfinance: One-time historical daily bulk pull for pre-2020 backfill only. Not used for live feeds.

### Secret Management (INF-009)
- Phase 1–2: python-dotenv. .env excluded from version control.
- Phase 3+: AWS Secrets Manager (or HashiCorp Vault).
- Config interface abstracted from Phase 1 — migration is a config change, not a code change.
- 90-day rotation schedule.
- **FINRA credentials:** FINRA API requires free OAuth registration at developer.finra.org (Client ID + Client Secret). Add `FINRA_CLIENT_ID` and `FINRA_CLIENT_SECRET` to .env template from Phase 1. Credentials provision within one business day. Token expires hourly — cache and refresh on 401.

### Devil's Advocate Data Sources (SAFE-006)
All polled once at session open. Crowding assessment is session-level, not tick-level.

| Source | Signal | Cost |
|---|---|---|
| IBKR options chain via ib_insync | Options skew (put/call ratio, IV skew) + Volume/OI anomaly (flag if volume > 3× 20-day avg OI) — Phase 3+ | Free (IB Gateway already connected) |
| FINRA bi-monthly data | Short interest (2-week lag, directional only) | Free |
| Unusual Whales API | ~~Real-time unusual options flow and dark pool prints~~ | **Excluded permanently** |
| Reddit PRAW mention volume | Social crowding — top-25 r/wsb or r/stocks = crowding flag | Free (already collected) |
| Grok x_search summary | X/Twitter crowding signal | Already paid (~$0.05/day) |
| Google Trends delta | Retail attention spike (>30pt 7-day delta = crowding flag) | Free (already collected) |
| Fear & Greed Index | Extreme Greed (>75) = flat +0.05 DA penalty on all positions | Free (already collected) |

**Tradier removed (v1.0):** IBKR options chain covers both options skew and volume/OI anomaly — no separate Tradier brokerage account required.

**Dark pool prints:** No viable free source. FINRA off-exchange data has a 2-week lag — too stale. Accepted as a permanent gap. 5 remaining sources provide sufficient crowding signal.

### Alerting (SAFE-007)
Telegram bot (python-telegram-bot). Three tiers:
- 🔴 **CRITICAL:** Daily circuit breaker triggered, MDD halt, Alpaca WebSocket disconnect, LLM API failure, Mode 2 execution error
- 🟡 **WARNING:** Sentiment T+60 advisory, regime shift detected, retraining triggered, model rollback initiated, DA veto rate outside 15–40% band for 5 consecutive days
- 🟢 **INFO:** Session open summary, daily P&L at 16:05 ET, weekly digest every Sunday

### Audit Log (SAFE-008)
JSONL format, one entry per event. Fields: signal_id, event_type, timestamp, ticker, strategy_type, regime_state, da_penalty_score, da_sub_scores, veto_decision, veto_reason, operator_confirmed, entry_price, stop_loss, target, position_size_usd, llm_narrative, exit_price, exit_reason, pnl_usd. 2-year retention.

---

## Asset Class Scope
| Asset Class | Phase | Broker | Notes |
|---|---|---|---|
| US Equities | Phase 1 | Alpaca | Primary. Tech sector focus. |
| US Options | Phase 3 | IBKR | Requires IBKR upgrade |
| Crypto | Phase 3 | Alpaca | BTC/ETH/~30 coins |
| Forex | Phase 4 | IBKR | Major pairs |
| Commodities | Phase 4 | IBKR | Gold, Oil as macro signals initially |
| HK Equities | Deferred | moomoo | Out of scope |

---

## Core Risk Rules (hardcoded, non-negotiable)
- Max risk per trade: **1% of account equity**
- Daily circuit breaker: **3% loss halts all trading for the day**
- MDD system halt: **15% drawdown freezes system pending manual review**
- Devil's Advocate veto threshold: **0.6** (lowered to **0.45** in Macro-Shock regime)
- Sentiment position hard-kill: **T+108 minutes**
- Amplitude zone filter: **Only act in top/bottom 25% of daily range** (relaxed to 35%/35% when ATR < 0.5%)
- Max correlated positions: **3 open positions with Pearson >0.7**
- Sector concentration ceiling: **40% max in any single GICS sector**
- Sentiment entry gate: **4 of 5 directional sources must agree** (Alpaca News FinBERT, Finnhub social, StockTwits, Reddit PRAW, Grok x_search — Google Trends and Fear & Greed are modifiers, not gate inputs)

---

## KPI Targets
| Metric | Target |
|---|---|
| Annualised Return | >15% Phase 1, >20% Phase 3 |
| Maximum Drawdown | <30% |
| Sharpe Ratio | >1.2 (rolling 90-day) |
| Directional Accuracy | >52% |
| Win Rate | >48% |
| Devil's Advocate veto rate | 15–40% (outside = system miscalibrated) |
| Model R² | >0.248 (Transfer Voting benchmark) |

---

## Cost Summary (Final)
| Phase | Monthly Cost | What You're Paying For |
|---|---|---|
| Phase 1–2 | **$0/month** | Everything is free |
| Phase 3 | **~$20–30/month** | VPS ($15–20) + LLM APIs ($4.50: Grok ~$1.50 + Haiku/GPT-4o mini ~$3) |
| Phase 4 | **~$20–30/month** | No new costs — DA agent uses sources already live from Phase 3 |

**Permanently excluded:** Benzinga Pro ($99/month), Polygon.io ($79/month), RavenPack ($10K+/year), X direct API ($200+/month), Unusual Whales ($50/month — dark pool prints accepted as gap, volume/OI covered free via IBKR).

---

## Tech Stack by Phase
| Phase | Key Tools |
|---|---|
| Phase 1 | alpaca-py, DuckDB, pandas, scikit-learn, scipy, PyWavelets (pywt), yfinance, python-telegram-bot, python-dotenv, finnhub-python, praw, transformers (FinBERT), pytrends-modern, requests (Fear & Greed) |
| Phase 2 | XGBoost, LightGBM, dtaidistance (DTW), Optuna, MLflow, statsmodels, xai-sdk (Grok x_search) |
| Phase 3 | Claude Haiku / GPT-4o mini API, LangGraph, ib_insync, FastAPI, TimescaleDB, AWS Secrets Manager |
| Phase 4 | Redis (state), Prometheus, Grafana |

---

## What Has NOT Been Built Yet
- Nothing. PRD v1.0 is complete. Implementation starts at Phase 1.
- **Next action:** Scaffold project structure → DB abstraction layer (INF-010) → DuckDB schema (including trends_signals and macro_sentiment tables) → Alpaca WebSocket feed → python-dotenv secret management → FinBERT install + batch inference pipeline → Google Trends poller → Fear & Greed poller → Telegram bot foundation. Do all of this before any trading logic is written.
