# APEX — Autonomous Personal Execution Assistant
### Product Requirements Document v1.0

> **Status:** Draft · Internal Use Only  
> **Author:** Solo Operator  
> **Broker:** Alpaca (Primary)  
> **Timeline:** Open-ended

---

## v1.0 Delta — Implementation Audit Changes

- Tradier removed from DA crowding sources — IBKR options chain (already connected Phase 3+) covers put/call ratio and IV skew at zero additional cost, eliminating need for a separate Tradier brokerage account
- STR-003 sentiment gate clarified from "4 of 7" to "4 of 5 directional sources" — Google Trends and Fear & Greed are weighted modifiers, not gate contributors; degraded-session fallback rule added
- `Backtesting.py` removed from Phase 1 stack — walk-forward harness (INF-007) built in-house; library architecture incompatible with multi-window spec
- `pytrends` replaced with `pytrends-modern` (GeneralMills/pytrends archived April 2025, read-only; drop-in replacement, identical API surface)
- `PyWavelets (pywt)` and `scipy` added to Phase 1 tech stack (required for INF-004 wavelet denoising and MDL-006 Ljung-Box test; previously implicit)
- `FINRA_CLIENT_ID` and `FINRA_CLIENT_SECRET` added to `.env` template — FINRA API requires free OAuth credentials, setup step only

---

## What We Are Building

APEX is a personal autonomous trading and analysis assistant built on three core convictions: that discipline beats prediction, that risk management is the only real edge, and that volatility is harvestable energy rather than noise to be avoided.

The system is not a black-box oracle. It is a structured decision engine that augments the solo trader's judgment with rules-based consistency, ML-derived signal, and an adversarial internal voice that challenges every trade before execution. It is built in four phases — infrastructure, logic, intelligence, and safety — each adding capability without compounding complexity at the execution layer.

Target accuracy floor

>50%

Break the 50% plateau via Transfer Learning + ASEF

Max risk per trade

1%

Hard-coded position sizing ceiling, never overridden

Devil's Advocate veto

0.6

Confidence penalty threshold — exceeding this blocks execution

> **Design Philosophy**

Complexity lives entirely in the backend. The frontend execution interface must remain ruthlessly simple — one signal, one decision. Every layer of sophistication in the model stack exists to produce a single clean output: trade or no trade, and at what size.

> **Autonomy Model — Resolved**

**Two modes only: Advisory and Autonomous.** Mode 1 (Advisory) is the permanent default — APEX surfaces signals, sizes positions, and explains its reasoning, but places no orders without explicit operator confirmation. Mode 2 (Autonomous) unlocks after Phase 4 is complete and paper-validated; APEX executes end-to-end without approval, with a pause switch always available to halt new order placement instantly. Mode 2 must be enabled manually per session — APEX never auto-starts execution on boot under any circumstances.

## The Three Pillars

These are not preferences — they are architectural constraints that every component must respect.

#### `IDL-001` — Rules-Based Consistency `[CRITICAL]`

The system must enforce its own rules unconditionally, even under adverse conditions. No override mechanism that bypasses the rules engine shall be exposed to the user in real-time. Trading is a framework for acting decisively while eliminating emotional bias — the system is the discipline.

#### `IDL-002` — Risk Management as Primary Objective `[CRITICAL]`

The primary function of APEX is capital preservation, not profit generation. Profit is a byproduct of consistently well-managed risk. All signal generation, position sizing, and execution logic must prioritise minimising drawdown before maximising return.

#### `IDL-003` — Volatility as Harvestable Energy `[HIGH]`

The system must not suppress or filter out volatility as noise. Instead, it must be architected to identify when volatility reaches actionable extremes — the top or bottom 25% of a movement distribution — and treat those zones as primary execution triggers.

## Asset Class Coverage

| Asset Class | In Scope | Phase | Broker | Notes |
| --- | --- | --- | --- | --- |
| **US Equities** | ✓ Full | Phase 1 | Alpaca | Primary asset class. Tech sector focus (NVDA, AAPL, META, etc.) |
| **US Options** | ✓ Full | Phase 3 | IBKR | Requires IBKR upgrade. Alpaca options support limited. |
| **Crypto** | ◐ Partial | Phase 3 | Alpaca | BTC/ETH/~30 coins via Alpaca. Same SDK, unified P&L. Dedicated exchange (Kraken) deferred to Phase 4+ for derivatives or broader altcoin coverage. |
| **Forex** | ◐ Partial | Phase 4 | IBKR | IBKR covers major pairs. Signal pipeline adapted from equities. |
| **Commodities** | ◐ Partial | Phase 4 | IBKR | Gold, Oil as macro signal inputs initially. Direct trading deferred. |
| **HK Equities** | ✗ Out of scope | — | — | Deferred. moomoo available if needed in future. |

> **Singapore Timezone — Operational Reality**

US market hours (9:30 AM–4:00 PM ET) map to **9:30 PM–4:00 AM SGT**. This is the primary operational constraint for a Singapore-based operator running Mode 1 Advisory. A per-trade confirmation model with no timeout would require the operator to trade overnight every session, which is not sustainable and creates fatigue-driven errors. The staged signal queue (OPS-001) resolves this: signals are prepared in pre-market analysis (4 AM–9:25 AM ET = 4 PM–9:25 PM SGT) and staged for batch review before session open. Intraday signals have a 30-minute confirmation timeout — expired signals are discarded, not auto-executed. The Telegram kill switch provides remote halt capability without requiring a screen.

> **PDT Rule — Conditional**

PDT rules only apply when Mode 2 autonomous execution is active via Alpaca on an account below $25,000. In Mode 1 Advisory, the operator executes signals manually through their own broker — PDT is entirely the operator's responsibility at that point. The PDT counter is a Phase 4 infrastructure requirement, not Phase 1. However, APEX will surface an informational PDT status display in Mode 1 as a convenience — it does not enforce, only informs.

## Broker Architecture

**Alpaca** — PRIMARY · Phase 1–2

REST + WebSocket API. Zero local daemon. Free paper trading. Free real-time US equity data (SIP feed). $0 commissions. Python SDK (alpaca-py). Simple API key auth — two env vars and you're live. PDT rules apply.

**Interactive Brokers** — SECONDARY · Phase 3+

Institutional-grade asset class coverage. Options, futures, forex, commodities. IB Gateway (headless, Docker) + ib\_insync Python. Deployed on the same persistent VPS as APEX cloud services — not TWS GUI. Port 4001 (live) / 4002 (paper). More complex but maximum market access.

moomoo

$0 options commissions. US + HK equities. Requires OpenD local gateway (complexity risk). Reserved as cost-optimisation layer once options strategies mature. Not active in initial build.

> **IBKR Cloud Deployment — Architecture Note**

IBKR integration requires IB Gateway (the headless version — not TWS) running as a persistent process. For cloud deployment (Phase 3), IB Gateway runs in a Docker container on the same persistent VPS as APEX's FastAPI service. This means the Phase 3 cloud deployment is a persistent VPS (e.g., AWS EC2 t3.small or DigitalOcean Droplet), not serverless/ephemeral. Serverless architectures (Lambda, Cloud Run) are incompatible with the IBKR connection model. Design Phase 3 infrastructure accordingly from the start — do not design for serverless and retro-fit.

### Alpaca API Constraints to Hardcode

| Constraint | Value | System Response |
| --- | --- | --- |
| **PDT limit** | 3 day trades / 5 rolling days | Informational display in Mode 1. Enforcement gate in Mode 2 only (Phase 4). |
| **Market hours** | 09:30–16:00 ET (21:30–04:00 SGT) | Extended-hours flag required for pre/post market. Staged signals prepared 04:00–09:25 ET. |
| **Data latency** | Real-time (WebSocket, SIP feed) | Primary feed; fallback to yfinance polling if disconnected. |
| **Fractional shares** | Supported (USD notional) | Enables precise 1% position sizing regardless of price. |
| **Short selling** | Supported (locate required) | Bearish signals trigger locate check before order. |
| **Historical data depth** | 5+ years daily OHLCV free; 2 years intraday 1-min free via SIP | Supplement with yfinance for deeper daily backtesting beyond 5 years. |

---

---

### Phase 1 · Data & Infrastructure

## The Foundation Layer

No intelligence layer can compensate for a broken data foundation. Phase 1 constructs the lowest-entropy data environment possible — clean, standardised, warehoused, and queryable in real-time. All subsequent phases are blocked until this phase is complete.

### Data Warehouse Schema

Implemented as a Snowflake-schema OLAP warehouse in DuckDB. The schema must be designed for PostgreSQL/TimescaleDB compatibility from day one — use only standard SQL types, avoid DuckDB-specific functions in the query layer, and route all DB access through the abstraction interface (INF-010).

```
# Core schema — internal factors table
internal_factors:
  - ticker: VARCHAR(10)
  - timestamp: TIMESTAMP
  - open, high, low, close, volume
  - atr_14, rsi_14, macd_12_26, obv
  - bb_upper_20_2, bb_lower_20_2, bb_mid_20  # 20-period, 2σ

# External macro factors table (regime context)
external_factors:
  - timestamp: TIMESTAMP
  - spy_close, qqq_close, vix_close
  - gold_price, crude_oil_price, dxy_index
  - fed_rate, yield_10y, yield_2y

# Sentiment table (NLP-derived, Phase 2+)
sentiment_signals:
  - ticker: VARCHAR(10)
  - source: ENUM(alpaca_news, finnhub_news, finnhub_social, stocktwits, reddit, grok_x, google_trends, fear_greed)

# Google Trends table
trends_signals:
  - ticker: VARCHAR(10)
  - interest_score: INTEGER  # 0–100 relative search interest
  - interest_7d_delta: FLOAT  # change vs prior 7-day window
  - sampled_at: TIMESTAMP

# Macro sentiment table
macro_sentiment:
  - timestamp: TIMESTAMP
  - fear_greed_score: INTEGER  # 0–100 (0=extreme fear, 100=extreme greed)
  - fear_greed_label: VARCHAR(20)  # extreme_fear / fear / neutral / greed / extreme_greed
  - polarity_score: FLOAT
  - relevance_score: FLOAT
  - ingested_at: TIMESTAMP

# Signal audit log — JSONL on disk, summary in DB
signal_log:
  - signal_id: UUID
  - timestamp: TIMESTAMP
  - ticker: VARCHAR(10)
  - strategy_type: VARCHAR(32)
  - da_penalty_score: FLOAT
  - veto_decision: BOOLEAN
  - operator_confirmed: BOOLEAN
  - staged_at: TIMESTAMP
  - expired_at: TIMESTAMP
```

#### `INF-001` — Standardised Python backtesting infrastructure `[CRITICAL]`

A unified backtesting module that ingests any strategy class and produces a standardised performance report (Sharpe, MDD, Annualised Return, Win Rate). Commission rate set to 0.025% to simulate real-world slippage even though Alpaca charges $0 — this is a conservatism buffer, not an error. All strategies validated on this harness before any live capital allocation.

#### `INF-002` — Multi-source sentiment architecture — 8 sources across 4 signal layers `[HIGH]`

Sentiment is not one signal — it is four distinct layers, each capturing a different aspect of market psychology. No single source dominates. Sources are aggregated into a per-ticker composite sentiment score at session open, with each layer weighted independently before combining. FinBERT runs locally on all text inputs — zero external scoring API cost.

**LAYER 1 — NEWS SENTIMENT**

**Alpaca News API** (free, included with Alpaca account): Real-time and historical Benzinga-powered news feed via WebSocket and REST. Primary news source. 200 calls/minute. Replaces the standalone $99/month Benzinga Pro subscription.  
**Finnhub news** (free tier, 60 req/min): Company news and market news as fallback. Also exposes a dedicated `company_news` and `news_sentiment` endpoint returning pre-aggregated buzz and sentiment scores — available on the free tier, no extra cost.  
**Scoring:** All headlines processed locally by FinBERT (ProsusAI/finbert, HuggingFace). Outputs positive/negative/neutral softmax probabilities per headline. Aggregated to a per-ticker polarity score at session open.

**LAYER 2 — SOCIAL SENTIMENT**

**StockTwits API** (free, no auth required): Ticker-specific retail trader sentiment. Provides bullish/bearish post counts and trending tickers.  
**Reddit PRAW** (free, personal non-commercial use, 100 req/min OAuth): Monitors r/wallstreetbets, r/stocks, r/options, r/investing. Pulls top 25–50 posts per session mentioning watchlist tickers from prior 24 hours. FinBERT scores each post. Reddit captures longer-form retail conviction and crowding that StockTwits misses.  
**Grok 4.1 Fast + `x_search`** (~$0.05/day): Single call per ticker at session open. Grok searches X internally and returns a synthesised sentiment summary and directional score. No separate X developer account or X API subscription required — the `x_search` tool is built into the Grok API. Grok is the only tool that can access real-time X/Twitter data at viable cost. Used for the X signal only — not for signal narration (Claude Haiku / GPT-4o mini handles narration).

**LAYER 3 — SEARCH INTEREST (RETAIL ATTENTION PROXY)**

**Google Trends via pytrends** (free, unofficial Python client): Fetches relative search interest for ticker symbols over the prior 7 days. Rising search interest is a leading indicator of retail attention before it converts to trade flow — often leads price by 1–3 sessions. Not a directional signal on its own; used to amplify or dampen the social sentiment weight. Polled once at session open per watchlist ticker.

**LAYER 4 — MACRO SENTIMENT CONTEXT**

**Fear & Greed Index (alternative.me API)** (free, JSON endpoint): Seven-input composite index — market momentum, stock price strength, stock price breadth, put/call ratio, junk bond demand, market volatility, and safe haven demand. Updated daily. Used as a regime-level sentiment overlay: extreme fear dampens bullish signals; extreme greed increases DA crowding penalty across all positions. Single API call per session open.

**All sources** timestamped and written to the `sentiment_signals` table on ingest. All sources abstracted behind the sentiment interface layer — vendor swap or source removal requires only a config change, no strategy code changes. If any single source fails, the composite score is computed from remaining sources with re-normalised weights.

#### `INF-003` — Z-score normalisation as default preprocessing `[HIGH]`

All numerical features undergo Z-score normalisation prior to model training to prevent scale variation (e.g. absolute price vs volume) from biasing learners. Normalisation parameters fitted on training window and frozen for inference. Refit on each retraining cycle (see MDL-007).

#### `INF-004` — ICA and Wavelet denoising pipeline `[MEDIUM]`

Raw price signals denoised using Independent Component Analysis (ICA) to decompose into independent non-Gaussian components. Wavelet transforms applied to separate useful signal frequencies from volatile noise. Applied as a batch preprocessing step on the training data — not applied at inference time (too computationally expensive for real-time signal generation).

#### `INF-005` — Multicollinearity Reduction Module (MRM) `[MEDIUM]`

Feature set pruned via VIF (Variance Inflation Factor) analysis and correlation thresholding to eliminate redundant indicator combinations. Research (Chan et al.) indicates MRM alone can improve returns by up to 47% by preventing model weight dilution across correlated inputs.

#### `INF-006` — PDT counter — informational Mode 1, enforcement Mode 2 + Alpaca only `[LOW]`

In Mode 1 Advisory: APEX displays an informational PDT counter showing day trades used in the current 5-day rolling window. No enforcement — operator is executing through their own broker. This display is a convenience, not a gate. In Mode 2 Autonomous (Phase 4): rolling 5-day counter enforced at infrastructure level before every intraday order on sub-$25k Alpaca accounts. Do not build the enforcement gate in Phase 1. Build the informational display only.

#### `INF-007` — Walk-forward validation — formalised spec `[CRITICAL]`

Static train/test splits are insufficient — they do not reflect how models degrade over time in live deployment. Walk-forward validation is mandatory for all strategy backtests. Parameters: training window = 252 trading days (1 year), test window = 63 trading days (1 quarter), step size = 21 trading days (1 month). Minimum 4 test periods must be completed before a strategy is eligible for live deployment. Results must be reported as the aggregate of all test windows, not cherry-picked from the best period.

#### `INF-008` — Historical data specification `[MEDIUM]`

Alpaca SIP feed (free) provides: 5+ years daily OHLCV, 2 years intraday 1-minute data. For walk-forward validation requiring deeper daily history (pre-2020), supplement with yfinance as a one-time historical bulk pull — yfinance is not suitable for live feeds but acceptable for historical backfill. Intraday backtests are limited to the 2-year Alpaca window. All historical data ingested once and stored in DuckDB; never re-fetched on every run.

#### `INF-009` — Secret and configuration management `[HIGH]`

Phase 1–2: python-dotenv with a .env file excluded from version control. All API keys (Alpaca, future LLM vendors) accessed via environment variables — never hardcoded. Phase 3+ (cloud deployment): migrate to AWS Secrets Manager or HashiCorp Vault. The abstraction layer must use a unified config interface from Phase 1 so that the migration from .env to Secrets Manager is a config change, not a code change. All secrets must be rotated on a 90-day schedule.

#### `INF-010` — Database abstraction layer for DuckDB → TimescaleDB migration `[CRITICAL]`

All database access must route through a thin repository/interface layer (e.g., a Python class with methods like `get_ohlcv(ticker, start, end)`, `write_signal(signal)`) rather than raw SQL calls scattered through the codebase. Use only standard SQL-92 types and syntax in the DuckDB schema — avoid DuckDB-specific functions like `read_parquet()` or `SAMPLE` in production queries. At Phase 3, swap the DuckDB backend for TimescaleDB by changing one connection string and the repository implementation — zero strategy or signal logic should need rewriting.

### Target Variables — The Flexible Target Framework

Raw next-day closing prices are not valid prediction targets due to high entropy (≈0.9969). APEX uses three smoothed targets that reduce entropy and produce cleaner model signals.

| Target | Entropy | Predictability | Use Case | Priority |
| --- | --- | --- | --- | --- |
| **MA\_Diff** (5-day MA difference) | ~0.985 | High | Primary signal for autonomous systems. 1–2% higher annualised return and 1–3% lower MDD than EMA targets. | Preferred |
| **EMA\_Diff** (5-day EMA difference) | ~0.982 | High | Early trend detection and entry timing. Sensitive to recent price shifts. | Secondary |
| **Close\_Diff** (raw daily close diff) | ~0.997 | Low | High-frequency noise capture only. Not used as primary signal. | Avoid |

> **Entropy Rule**

Every 0.01 reduction in target entropy directly correlates to a measurable reduction in Maximum Drawdown. Backtesting confirms: reducing from Close\_Diff (0.997) to MA\_Diff (0.985) yields a 1–3% lower MDD without sacrificing return.

---

### Phase 2 · The Logic Engine

## Hybrid Fusion Modeling Stack

Single-model systems fail during regime shifts. APEX uses a three-tier "Model of Models" stack — ensemble base, fusion layer, and transfer learning — to produce a signal that generalises across market conditions. The regime classifier (MDL-006) is a prerequisite for strategy switching and must be built before any regime-dependent logic is deployed.

### Tier 1 — Ensemble Base

#### `MDL-001` — Diverse ensemble base layer `[CRITICAL]`

Deploy Random Forest, XGBoost, LightGBM, AdaBoost, and Decision Tree as the base ensemble. This diversity captures both complex non-linear interactions (tree ensembles) and linear residuals (DT). No single algorithm dominates the stack.

### Tier 2 — Fusion Layer

#### `MDL-002` — Stacking with linear meta-model `[HIGH]`

5-fold cross-validation generates meta-features from the ensemble. A linear regression meta-model makes the final prediction — the simplicity of linear regression prevents the overfitting trap common to complex meta-learners. Risk-averse portfolios default to Blending (narrowest drawdown range: 29.2%–40.1%).

#### `MDL-003` — Blending with held-out validation set `[HIGH]`

A strictly held-out validation set (no look-ahead contamination) is used for blending weights. This prevents information leakage and produces the most conservative risk-adjusted output in the fusion tier. Default for live trading.

### Tier 3 — Transfer Learning via DTW

#### `MDL-004` — Dynamic Time Warping transfer weights `[HIGH]`

Unlike Pearson correlation (linear-only), DTW measures temporal shape similarity between assets — accounting for the fact that correlated stocks may follow the same trend at different speeds. Transfer weight w\_i = 1/d\_i (reciprocal of DTW distance). Higher DTW similarity = higher knowledge transfer influence. DTW computed over a 63-day rolling window (1 quarter).

#### `MDL-005` — Cross-stock knowledge sharing universe `[MEDIUM]`

Source domain (stable large-cap): AAPL, MSFT, GOOG. Transfer targets: TSLA, NVDA, AMD, AVGO, META, ORCL. Knowledge flows from stability to volatility. TSLA prediction, for example, benefits from AAPL's structural patterns — mitigating TSLA's sensitivity to CEO commentary.

#### `MDL-006` — Regime classifier — rule-based, 5 states `[CRITICAL]`

**This is a prerequisite for all regime-dependent logic in Phase 2.** Without it, strategy mode selection, architecture switching, and the macro shock veto path cannot function. Regime is classified at session open using three inputs: (1) VIX closing level, (2) 20-day ATR percentile for the traded ticker (vs its own 252-day history), (3) 30-day rolling autocorrelation of daily returns (Ljung-Box test for trend presence).  
  
Regime states and thresholds:  
• **Trending-Bullish**: VIX < 18, ATR percentile < 70th, positive autocorrelation signal, price above 20-day MA  
• **Trending-Bearish**: VIX < 18, ATR percentile < 70th, positive autocorrelation signal, price below 20-day MA  
• **Range-Bound**: VIX 15–25, ATR percentile < 50th, no significant autocorrelation (p > 0.05)  
• **High-Volatility**: VIX 25–35 or ATR percentile > 80th  
• **Macro-Shock**: VIX > 35 — Devil's Advocate veto threshold lowered to 0.45, new positions frozen pending operator review  
  
Implementation: Phase 2 uses rule-based classification. HMM-based regime detection is a Phase 3 upgrade path if rule-based accuracy proves insufficient.

#### `MDL-007` — Model retraining cadence and experiment versioning `[HIGH]`

All model versions tracked in MLflow (Phase 2 tech stack addition). Retraining schedule:  
• **Scheduled:** Monthly, on the first Sunday of each month. Full retrain on 252-day rolling window. New model promoted to production only if walk-forward R² meets or exceeds the current production model.  
• **Event-triggered:** Initiated within 24 hours if any of: (a) VIX closes above 30 for 3 consecutive days, (b) regime classifier detects a state change persisting for 5+ sessions, (c) rolling 21-day directional accuracy drops below 50% (3 standard deviations below baseline).  
• **Rollback:** Previous production model retained in MLflow. If new model underperforms on first 21 live trading days, auto-rollback to prior version with alert to operator.

#### `MDL-008` — DTW weight recomputation schedule `[MEDIUM]`

Transfer weights are not static. DTW distances change as stocks diverge structurally over time. Recomputation schedule:  
• **Full recomputation:** Monthly, aligned with the model retraining cycle. All source-target pairs recomputed over 63-day window.  
• **Targeted recomputation:** On regime shift detection (MDL-006 state change), recompute DTW weights only for tickers affected by the regime change within 24 hours.  
• **Weight floor:** Minimum transfer weight w\_i = 0.05. No source asset is completely excluded even when DTW distance is high — this prevents brittleness from spurious short-term divergence.

### Market Regime Awareness

| Regime Type | Example Assets | Strategy Mode | Architecture Choice |
| --- | --- | --- | --- |
| **Trending-Bullish / Bearish** | NVDA, AVGO | Trend Following / ORB | Transfer Voting — highest annualised return |
| **Range-Bound** | AMD, META | Mean Reversion | Blending — narrowest drawdown |
| **High-Volatility** | TSLA, crypto | Statistical Arbitrage / B&R | DTW Transfer + EMA\_Diff target |
| **Macro-Shock** | All assets | Defensive / Veto | DA veto threshold lowered to 0.45; new positions frozen |

### Core Strategy Modules

#### `STR-001` — Opening Range Breakout (ORB) `[HIGH]`

Automated high-velocity trades within the 5–15 minute morning window. Opening range defined as high/low of the first 5-minute candle. Breakout above range high = long signal; below range low = short signal. Volume confirmation: current 5-minute volume must exceed 1.5× the 20-day average volume for the same 5-minute window. Only active in Trending regime.

#### `STR-002` — Break and Retest `[HIGH]`

Entry on pullback to broken level after structural break — ensures we are not buying the rip into a liquidity exhaustion point. Supply/demand zones derived from raw volume profile (20-day volume distribution), not lagging oscillators. Active in Trending and High-Volatility regimes.

#### `STR-003` — Sentiment-Driven Momentum `[MEDIUM]`

A composite sentiment score across all 8 sources is computed at session open. A bullish composite exceeding a threshold (e.g. +0.6 normalised) on a ticker triggers a momentum entry consideration. Each layer contributes independently:  
  
News polarity (FinBERT on Alpaca + Finnhub) → headline sentiment direction.  
StockTwits bull/bear ratio → short-term trader bias.  
Reddit PRAW FinBERT score → retail conviction depth.  
Grok x\_search X sentiment → real-time social chatter.  
Finnhub social sentiment score → aggregated alternative social signal.  
Google Trends delta → retail attention acceleration (amplifier, not primary signal).  
Fear & Greed Index → macro overlay (extreme fear suppresses bullish entries; extreme greed increases DA crowding penalty).  
  
Hard-kill at 108 minutes post-entry regardless of P&L. Not active in Range-Bound or Macro-Shock regime. The strategy only fires when at least 4 of the 5 directional sentiment sources agree (Alpaca News FinBERT, Finnhub social, StockTwits, Reddit PRAW, Grok x\_search). Google Trends and Fear & Greed are weighted modifiers — they adjust DA penalty and composite weighting but do not count toward the gate. If fewer than 3 directional sources return a valid score on a given session (e.g., API outages), the gate reduces to "majority of available sources" with a mandatory +0.10 DA penalty applied to account for reduced confidence. Single-source conviction is never sufficient for a sentiment entry.

---

### Phase 3 · Intelligence Layer

## Agentic LLM Architecture

Phase 3 moves APEX from a static predictor to a context-aware reasoning agent capable of real-time narrative generation, tool use, and multi-step task execution. The LLM layer does not make trading decisions — it explains, contextualises, and challenges. Phase 3 also introduces the cloud deployment and IBKR integration.

#### `LLM-001` — Two-LLM architecture — Grok for X signal, Haiku/GPT-4o mini for narration `[HIGH]`

APEX uses two LLMs for two distinct, non-overlapping purposes:  
  
**Grok 4.1 Fast** — X/Twitter sentiment only. Called once per ticker at session open via the built-in `x_search` server-side tool. Returns a synthesised real-time X sentiment summary and directional score. No separate X API subscription or X developer account required. Cost: $0.20/M input + $0.50/M output tokens + $5/1,000 tool calls ≈ $0.05/day at 10 tickers/session. Grok is not used for narration, reasoning, or any other task — only for the X data access it uniquely provides.  
  
**Claude Haiku 4.5 or GPT-4o mini** — Signal narration only. Generates 3–5 sentence plain-language narrative for every trade signal: what the model saw, why it triggered, macro context, primary risk. Cost: ~$0.10/day at 50 signals/session. Use whichever provider has better uptime or pricing at the time of implementation — both use identical prompt structure.  
  
LangGraph orchestrates both. Neither LLM accesses live trading functions or can place orders. FinBERT handles all local sentiment scoring — LLMs do not score headlines. Total combined LLM cost: ~$0.15/day, ~$4.50/month.

#### `LLM-002` — Context-aware signal narration `[HIGH]`

For every trade signal generated by the logic engine, the LLM produces a 3–5 sentence plain-language narrative: what the model saw, why it generated a signal, what macro context is relevant, and what the primary risk is. This narrative is logged alongside every trade in the audit log and displayed in the Mode 1 confirmation screen.

#### `LLM-003` — Market event severity classification `[MEDIUM]`

LLM agent monitors Benzinga news feed and generates an event severity classification (Low / Medium / High / Halt) for each market event. High-severity events trigger a manual review gate before any new positions are opened. Halt events freeze new execution entirely and send Telegram alert to operator. The LLM generates this classification — it is not a keyword search.

#### `LLM-004` — Sentiment alpha decay enforcement `[HIGH]`

The LLM layer tracks timestamp of all sentiment-triggered entries. At T+60 minutes, it generates an advisory flag displayed to the operator. At T+108 minutes, it triggers an automatic close instruction to the execution layer, irrespective of current P&L. This is hardcoded, not configurable.

#### `LLM-005` — LLM cost monitoring and rate limiting `[MEDIUM]`

Both LLM APIs are metered and logged per session. Daily cost breakdown:  
Grok `x_search`: ~$0.05/day (10 ticker queries × $5/1,000 tool calls + token cost).  
Haiku / GPT-4o mini narration: ~$0.10/day (50 signals × ~200 output tokens).  
**Total: ~$0.15/day (~$4.50/month).** The $5/day hard cap remains as a wide safety rail against runaway loops. If daily cap is reached, LLM narration is suspended and Grok x\_search is paused for the remainder of the session — signals continue without LLM context. Operator notified via Telegram. Response caching (24-hour TTL) for identical ticker + regime + signal-type combinations reduces calls further.

### Agent Tool Permissions

| Tool | LLM Agent Access | Rationale |
| --- | --- | --- |
| Market data read | ✓ Full | Core function |
| Warehouse query | ✓ Full | Historical context needed |
| Signal generation log | ✓ Read | Narration context |
| Alpaca News / Finnhub news + social feed | ✓ Read | News event classification and sentiment |
| Reddit PRAW / StockTwits feed | ✓ Read | Social sentiment context |
| Grok x\_search output | ✓ Read | X/Twitter sentiment summary (pre-computed by Grok, read-only here) |
| Google Trends / Fear & Greed data | ✓ Read | Retail attention and macro context |
| FinBERT scoring output | ✓ Read | Pre-scored sentiment available at ingest |
| Order placement | ✗ None | LLM must never directly place orders |
| Risk parameter override | ✗ None | Safety layer only |
| External web search | ✓ Limited | News context only, rate-limited |

---

### Phase 4 · The Safety Layer

## The Devil's Advocate Agent

The most important agent in the system is the one whose job is to veto trades. Before any signal reaches the execution layer, it must pass through the Devil's Advocate — an adversarial sub-agent whose sole purpose is to find reasons not to trade.

#### `SAFE-001` — Adversarial challenge layer `[CRITICAL]`

An independent agent receives every trade signal before execution. It generates a composite confidence penalty score (0.0–1.0) based on four sub-scores: source credibility, counterfactual simulation, crowding assessment, and regime fit. If the penalty exceeds 0.6 (or 0.45 in Macro-Shock regime), the trade is automatically vetoed and logged.

### Penalty Sub-Score Components

| Sub-Score | What It Measures | Data Source | Veto Contribution |
| --- | --- | --- | --- |
| **Source credibility** | Ensemble confidence level, training data quality, regime match between signal's assumed regime and current detected regime | Internal model confidence scores + MDL-006 regime state | 0–0.3 |
| **Counterfactual simulation** | What would have happened to similar signals (same ticker, same strategy type, similar regime) in the past 30 trading days? | Signal log (signal\_log table) — prior 30-day lookback | 0–0.25 |
| **Crowding assessment** | Are too many participants already in this trade? Options skew, volume/OI anomaly, short interest, social crowding | IBKR options chain via ib\_insync (options skew + volume/OI anomaly, free Phase 3+), FINRA (short interest, free), Reddit PRAW + Grok x\_search (social crowding, free) | 0–0.25 |
| **Regime fit** | Does the strategy type match the current MDL-006 regime state? (e.g., ORB in Range-Bound = penalty) | MDL-006 regime classifier output | 0–0.2 |

#### `SAFE-002` — The 0.6 Veto Rule — hardcoded threshold `[CRITICAL]`

If total penalty score ≥ 0.6 (or ≥ 0.45 in Macro-Shock regime), the trade is vetoed. This threshold is not user-configurable in real-time. It can only be adjusted via a deliberate configuration change with a 24-hour cooldown period. The veto reason and all sub-scores are logged in the audit log and surfaced in the daily review report.

#### `SAFE-003` — Position sizing enforcement `[CRITICAL]`

All positions are sized at a maximum of 1% risk per trade (defined as maximum loss if stop-loss is triggered). The system calculates position size as: `(account_equity × 0.01) / (entry_price − stop_loss_price)`. This is computed before order placement and cannot be overridden by any other layer. Alpaca fractional shares enable precise execution of this sizing at any price level.

#### `SAFE-004` — Amplitude zone filter — Noise Zone Exclusion `[HIGH]`

Signals generated when the market is in the middle 50% of its daily movement range (the "noise zone") are suppressed. Execution only triggers in the upper 25% (for shorts) or lower 25% (for longs) of the amplitude distribution — where reversal probability or conviction is statistically elevated. Amplitude percentiles are computed over a 20-day rolling window. In low-volatility regimes where the absolute range is very tight (<0.5% ATR), the amplitude filter is relaxed to 35%/35% to avoid signal starvation — this case must be logged and flagged for operator awareness.

#### `SAFE-005` — Algorithmic presence ceiling `[LOW]`

APEX must not exceed a 10% algorithmic contribution to any single security's daily volume. Beyond 10%, increased automation offers diminishing returns to liquidity and increases market impact. This threshold is monitored and the system throttles frequency when approaching the ceiling.

#### `SAFE-006` — Devil's Advocate data source specifications `[HIGH]`

Data sources for each crowding sub-score component. All polled once per session at open. All sources are free.  
  
**Options skew + volume/OI anomaly:** IBKR options chain via `ib_insync` (free, Phase 3+ when IB Gateway is already connected). Pull near-ATM put/call ratio and IV skew at session open for directional options sentiment. Flag tickers where total options volume exceeds 3× the 20-day average open interest for the volume/OI anomaly signal. A single IBKR connection covers both sub-signals — Tradier brokerage account not required.  
  
**Volume/OI anomaly:** IBKR options chain via `ib_insync` (free, Phase 3+ when IBKR is already connected). Pull options chain at session open. Flag tickers where total options volume exceeds 3× the 20-day average open interest — the same signal commercial flow scanners surface, computed from IBKR data at zero additional cost. Unavailable in Phase 1–2; that sub-score component is skipped and weights re-normalised until Phase 3.  
  
**Short interest:** FINRA bi-monthly data (free). 2-week lag — directional crowding signal only.  
  
**Social crowding — Reddit:** PRAW mention volume in r/wallstreetbets and r/stocks over prior 24 hours. Top-25 appearance = crowding flag.  
  
**Social crowding — X:** Grok x\_search summary. Elevated bullish chatter or trending mention volume increases crowding penalty.  
  
**Retail attention — Google Trends:** 7-day delta >30 points = crowding flag.  
  
**Macro overlay — Fear & Greed:** Extreme Greed (>75) adds flat +0.05 DA penalty across all positions.  
  
**Dark pool prints:** No viable free source exists. FINRA off-exchange data has a 2-week lag — too stale. Accepted as a permanent gap. Unusual Whales ($50/month) excluded — the remaining 5 sources provide sufficient crowding signal without it.

#### `SAFE-007` — Alerting and notification specification `[HIGH]`

All system alerts routed via Telegram bot (python-telegram-bot library). This gives the Singapore-based operator remote visibility without requiring screen access. Alert categories and triggers:  
  
🔴 **CRITICAL alerts** (immediate notification): Daily circuit breaker triggered, MDD system halt, Alpaca WebSocket disconnect, LLM API failure, Mode 2 execution error.  
  
🟡 **WARNING alerts**: Sentiment T+60 advisory, regime shift detected, retraining triggered, model rollback initiated, DA veto rate outside 15–40% band for 5 consecutive days.  
  
🟢 **INFO alerts**: Session open summary (staged signals ready for review), daily P&L report at 16:05 ET, weekly performance digest every Sunday.  
  
Remote kill switch: Telegram command `/halt` immediately suspends new signal generation and order placement without closing existing positions. `/status` returns current open positions, daily P&L, and active mode.

#### `SAFE-008` — Audit log format specification `[HIGH]`

Every signal, veto, operator confirmation, and trade outcome is written to a JSONL (newline-delimited JSON) audit log file. One entry per event. Fields per entry:  
  
`signal_id` (UUID), `event_type` (signal\_generated / staged / confirmed / vetoed / expired / executed / closed), `timestamp` (ISO 8601 UTC), `ticker`, `strategy_type`, `regime_state`, `da_penalty_score`, `da_sub_scores` (object), `veto_decision` (bool), `veto_reason` (string), `operator_confirmed` (bool), `entry_price`, `stop_loss`, `target`, `position_size_usd`, `llm_narrative` (string), `exit_price`, `exit_reason`, `pnl_usd`.  
  
Log retention: 2 years minimum. The JSONL file is the source of truth; the signal\_log DB table is a queryable summary. Both are written atomically.

---

## Execution Decision Framework

### Operational Model — Singapore Timezone

#### `OPS-001` — Staged signal queue for Mode 1 Advisory `[CRITICAL]`

US market hours (9:30 AM–4:00 PM ET) fall at 9:30 PM–4:00 AM SGT. A per-trade live confirmation model is not operationally sustainable for a Singapore-based operator. The staged signal queue resolves this without compromising Mode 1 integrity.  
  
**Pre-session staging (4:00–9:25 AM ET = 4:00–9:25 PM SGT):** APEX runs pre-market analysis on the watchlist using overnight data. Any signals meeting all entry criteria are staged with full context (entry level, stop, target, position size, DA score, LLM narrative). The operator reviews the staged queue at 9:25 PM SGT and pre-approves or rejects each signal before the session opens.  
  
**Signal queue display:** Signals are displayed ranked by DA clearance score (lowest penalty = highest confidence, shown first). By default the UI surfaces the top signals, but the operator can scroll to view and act on all staged signals — no hard cap is enforced. The natural execution ceiling is already governed by the 1% risk-per-trade rule and the 3% daily circuit breaker; a UI cap adds no risk protection and only limits operator visibility.  
  
**Intraday signals:** Signals generated during the live session (ORB, B&R) are routed to Telegram with a 30-minute confirmation window. If no confirmation is received within 30 minutes, the signal expires and is discarded — never auto-executed. The expiry is logged in the audit log.  
  
**Emergency halt:** Telegram command `/halt` suspends all staged and intraday signals instantly. Available 24/7.

### Trade Entry Criteria (all must be true)

#### `EXE-000` — Autonomy model: two modes, advisory default, autonomous gated on Phase 4 `[CRITICAL]`

APEX has exactly two operating modes. **Mode 1 — Advisory (default, always):** signals are generated, sized, staged (OPS-001), and explained, but no order is submitted without explicit operator confirmation. The confirmation screen must display entry price, stop-loss, target, position size, DA penalty score, regime state, and LLM narrative before the operator approves or rejects. Staged signals are ranked by DA clearance score — the operator sees all signals and decides how many to act on. Intraday confirmations via Telegram; pre-session confirmations via the staged queue review interface. **Mode 2 — Autonomous (locked until Phase 4 validated):** APEX executes the full trade lifecycle without approval. A `/halt` Telegram command is always available. Mode 2 must be enabled manually at the start of each session — it is never on by default and never auto-starts on boot. The upgrade from Mode 1 to Mode 2 requires Phase 4 fully complete and a minimum 3-month paper trading validation (Sharpe >1.2, directional accuracy >52%).

#### `EXE-001` — Amplitude zone condition `[CRITICAL]`

Price must be in upper or lower 25% of the rolling 20-day amplitude distribution. Noise zone (middle 50%) signals are discarded, not queued. Exception: in low-volatility regimes (ATR < 0.5%), zone relaxed to 35%/35% with mandatory operator flag.

#### `EXE-002` — Model signal alignment `[CRITICAL]`

MA\_Diff or EMA\_Diff prediction must be directionally aligned with the volume trend (OBV). Divergence between price signal and volume signal blocks execution.

#### `EXE-003` — Devil's Advocate clearance `[CRITICAL]`

Penalty score must be below 0.6 (0.45 in Macro-Shock regime). Trade is blocked until a new signal is generated — not retried with the same signal.

#### `EXE-004` — Regime strategy match `[HIGH]`

The strategy type being triggered must match the current regime classification (MDL-006). ORB signals in Range-Bound regime are blocked. Mean-reversion signals in Trending regime are blocked. This check runs before the Devil's Advocate — it is a pre-filter, not a penalty contributor.

#### `EXE-005` — PDT counter check — Mode 2 + Alpaca only `[LOW]`

Only enforced when Mode 2 autonomous execution is active and Alpaca is the execution broker on an account below $25,000. In Mode 1 Advisory, informational display only (INF-006). Deferred to Phase 4.

### Trade Exit Criteria

| Exit Type | Trigger | Priority |
| --- | --- | --- |
| **Stop-loss** | Price hits pre-calculated stop (position sizing input). Non-negotiable. | CRITICAL |
| **Take-profit** | Price reaches 2× risk reward target (2R minimum). System-managed trailing stop optional at 1.5R. | HIGH |
| **Sentiment kill** | T+108 minutes for sentiment-triggered entries. Hard close regardless of P&L. | CRITICAL |
| **Regime shift** | MDL-006 regime state changes to Macro-Shock. All open positions reviewed; new positions frozen. | HIGH |
| **End-of-day** | All intraday positions closed by 15:55 ET. No overnight intraday holds. | MEDIUM |
| **Staged signal expiry** | Pre-staged or intraday signal not confirmed within 30-minute window is discarded and logged. Never auto-executed. | CRITICAL |

## Capital Preservation Rules

Max risk / trade

1%

Of total account equity

Max daily loss

3%

Circuit breaker — trading halts for the day

Max drawdown

15%

System-level halt pending strategy review

#### `RISK-001` — Daily loss circuit breaker `[CRITICAL]`

If realised + unrealised loss exceeds 3% of account equity in a single trading day, all open positions are closed and no new positions are opened for the remainder of that day. The counter resets at 00:00 ET. This is enforced at the infrastructure level, not the strategy level. Telegram CRITICAL alert fired immediately.

#### `RISK-002` — Correlation-based position limit `[HIGH]`

Maximum of 3 open positions with Pearson correlation >0.7 at any time. This prevents pseudo-diversification where multiple positions behave identically under stress. DTW similarity scores supplement Pearson for the correlation check.

#### `RISK-003` — Sector concentration ceiling `[MEDIUM]`

Maximum of 40% of portfolio notional in a single GICS sector at any time. Tech sector positions are tracked separately given the tech-heavy focus of the transfer learning universe.

## How We Measure Success

| Metric | Target | Measurement Method | Frequency |
| --- | --- | --- | --- |
| **Annualised Return** | >15% (Phase 1), >20% (Phase 3) | ASEF backtesting harness + walk-forward validation on live paper account | Monthly |
| **Maximum Drawdown** | <30% | Blending architecture. MA\_Diff target reduces MDD by 1–3% vs EMA\_Diff. | Real-time |
| **Sharpe Ratio** | >1.2 | Rolling 90-day window. Risk-free rate: 3-month USD T-bill yield. | Weekly |
| **Signal Accuracy** | >52% directional | Predicted direction vs actual close direction. Breaking the 50% plateau. | Weekly |
| **Win Rate** | >48% | Lower acceptable given 2R profit target skewing expectancy positive. | Weekly |
| **Devil's Advocate veto rate** | 15–40% | Below 15% = system too permissive. Above 40% = system overcautious. Both trigger review. | Daily |
| **Model R²** | >0.248 (Transfer Voting benchmark) | Matches best-in-class result from ASEF research. Checked per retraining cycle. | Per retrain |
| **Sentiment signal ratio** | 10–30% of signals have sentiment confirmation | Tracks how often FinBERT/Reddit/StockTwits contribute a signal boost vs. signal block. Outside band = sentiment pipeline may be miscalibrated. | Weekly |
| **LLM API daily cost** | <$5 USD/day hard cap; realistic ~$0.10/day | Metered per session using Haiku/GPT-4o mini tier. Alert if approaching cap. | Daily |

---

## Build Sequence

PHASE 1

Data & Infrastructure

Snowflake-schema OLAP warehouse in DuckDB with DB abstraction layer (INF-010). Alpaca WebSocket ingest (SIP feed). Z-score normalisation pipeline. Walk-forward backtesting harness with 0.025% commission (INF-007). ICA/Wavelet denoising. Secret management via python-dotenv (INF-009). Historical data pipeline (Alpaca + yfinance backfill). Informational PDT display. Paper trading environment validated end-to-end. Telegram bot foundation (SAFE-007 alerts).

alpaca-py
DuckDB
pandas
scikit-learn
yfinance
python-telegram-bot
python-dotenv
finnhub-python
praw
transformers (FinBERT)
pytrends-modern
PyWavelets (pywt)
scipy
requests (fear/greed)

PHASE 2

Logic Engine (Hybrid ML)

Regime classifier built first (MDL-006) — gates all strategy switching. Ensemble base (RF, XGB, LGBM, AdaBoost). Stacking + Blending fusion. DTW-based Transfer Learning (63-day window, MDL-008). MA\_Diff/EMA\_Diff targets. MRM. MLflow (MDL-007). Retraining pipeline with rollback. ORB + Break-and-Retest strategies. Staged signal queue (OPS-001). Full 8-source sentiment pipeline live: Alpaca News + Finnhub (news + social endpoint) + FinBERT local scoring + StockTwits + Reddit PRAW + Grok x\_search (X data) + Google Trends + Fear & Greed Index. Multi-source composite score feeds DA crowding assessment from day one.

XGBoost
LightGBM
dtaidistance
Optuna
MLflow
statsmodels
praw
transformers
finnhub-python
xai-sdk (Grok)
pytrends-modern

PHASE 3

Intelligence Layer (LLM)

Claude Haiku / GPT-4o mini analyst agent via LangGraph. Context narration for every signal (~$0.10/day at 50 signals). News event severity classification (Alpaca News API). Sentiment alpha decay enforcement (T+108 kill). LLM cost monitoring — $5/day safety cap (realistic spend ~$3/month). IBKR integration — headless IB Gateway in Docker on persistent VPS. Cloud deployment (persistent VPS, not serverless). DB migration to TimescaleDB. AWS Secrets Manager for secret management.

Claude Haiku / GPT-4o mini
LangGraph
Alpaca News API
ib\_insync
FastAPI
TimescaleDB

PHASE 4

Safety Layer (Devil's Advocate)

Adversarial challenge agent with 4-component penalty score (SAFE-001). DA data sources fully live: IBKR options chain via ib\_insync (options skew + volume/OI anomaly — already connected from Phase 3), FINRA (short interest), Reddit PRAW + Grok x\_search (social crowding). 0.6 veto rule hardcoded (0.45 in Macro-Shock). Amplitude zone filter with low-vol relaxation. Daily circuit breaker (3% daily loss halt). 15% MDD system halt. Correlation-based position limit. Sector concentration ceiling. Full JSONL audit log (SAFE-008). PDT enforcement gate. **Mode 2 autonomous unlock gate** — min 3 months paper validation, Sharpe >1.2, directional accuracy >52%. Enabled per session by operator only. No new monthly costs added at this phase.

Custom agent framework
Redis (state)
Prometheus
Grafana

## Known Risks & Mitigations

RiskLikelihoodImpactMitigation

Alpha decay — model performance degrades over time as signals become crowded

HIGH

HIGH

Monthly scheduled retraining + event-triggered retraining (MDL-007). MLflow rollback available. Regime classifier detects structural shifts early.

Alpaca API outage during live trading session

MED

HIGH

All open positions moved to GTC limit orders on disconnect. WebSocket reconnect with exponential backoff. Telegram CRITICAL alert sent immediately. yfinance as backup data source.

Overfitting — backtested performance fails to translate to live

HIGH

HIGH

Walk-forward validation mandatory (INF-007, min 4 test periods). Blending architecture. 0.025% commission baked into all backtests. Minimum 6-month paper trading before live capital.

Sentiment signal manipulation (pump-and-dump via social media)

MED

MED

T+108 hard-kill. Crowding penalty in Devil's Advocate. Benzinga relevance scoring filters low-credibility sources. StockTwits volume-weight polarity to reduce single-account manipulation.

Range-bound regime misclassified as trend — losses on AMD-type assets

HIGH

MED

MDL-006 regime classifier is a mandatory pre-filter. Range-bound assets default to Blending + mean-reversion strategy. ORB blocked in Range-Bound regime (EXE-004).

Singapore timezone fatigue — operator making poor decisions at 2AM

HIGH

HIGH

OPS-001 staged signal queue. Pre-session review at 9:25 PM SGT. Intraday signals have 30-min Telegram window; expire if not confirmed — never auto-execute. Telegram /halt available without screen.

IBKR IB Gateway process crash in cloud deployment

MED

HIGH

Docker restart policy set to always. Heartbeat monitor checks IB Gateway connectivity every 60 seconds. Telegram CRITICAL alert on disconnect. Phase 3 options/forex strategies suspended on IB Gateway loss.

Sentiment vendor API changes or outages (Alpaca News, Finnhub, StockTwits, Reddit PRAW)

LOW

MED

Four independent free sources — no single point of failure. Alpaca News outage: fall back to Finnhub. Finnhub outage: skip news sentiment for session, run on technical signals only. StockTwits/Reddit outage: social sentiment zeroed out, DA crowding assessment falls back to FINRA short interest only. All sources abstracted behind interface layer — vendor swap is a config change.

xAI / Grok platform instability — SpaceX acquisition, pricing changes, or API deprecation

MED

LOW

Grok is used for one purpose only (X sentiment via x\_search). If Grok API changes pricing, is acquired, or is discontinued: drop the X sentiment layer and fall back to the remaining 7 sources. The composite scoring system re-normalises weights automatically. No strategy depends exclusively on X data — it is one signal among many.

Google Trends pytrends-modern rate limiting or unofficial API changes

MED

LOW

pytrends-modern (replacement for archived pytrends) is an unofficial client — Google may throttle or block requests without notice. Mitigate with conservative polling (once per session, per ticker, with 2-second delays between requests) and the built-in retry/backoff on init. If throttled: skip Google Trends for the session, log the failure, continue with remaining 5 directional sources. Google Trends is an amplifier signal only — its absence does not block signal generation.

LOW

LOW

APEX is a personal non-commercial system — current free tier terms apply. If Reddit reclassifies personal trading tools as commercial, Reddit sentiment is dropped entirely with no cost impact. StockTwits continues as social signal fallback. Reddit contributes crowding context, not the primary trade signal — losing it does not break any strategy.

FinBERT local inference too slow for real-time session use on VPS CPU

LOW

LOW

FinBERT is run at session open on a batch of headlines (25–100 items), not tick-by-tick. Inference on CPU for 100 short headlines takes ~5–15 seconds — acceptable for pre-session staging. If Phase 3 VPS is underpowered, inference is offloaded to HuggingFace Inference API (free tier, 30k tokens/month) or a lightweight distilled FinBERT variant is substituted.

LOW

HIGH

.env excluded from all version control via .gitignore. All keys accessed through config interface (INF-009). Secrets Manager migration at Phase 3. 90-day rotation schedule enforced.

PDT rule violation — 4th day trade on sub-$25k Alpaca account in Mode 2

LOW

HIGH

Not relevant in Mode 1 Advisory — operator executes via their own broker. In Mode 2 via Alpaca: rolling 5-day counter enforced at infrastructure level. Informational display in Mode 1 (INF-006).

## Decision Log

#### `OQ-001` — Database selection: DuckDB (Phase 1–2) → TimescaleDB (Phase 3+) `[RESOLVED]`

**RESOLVED.** Phase 1–2: DuckDB. Zero server setup, columnar storage purpose-built for rolling aggregates and vectorised OHLCV scans. Phase 3+: TimescaleDB. Migration is clean via the DB abstraction layer (INF-010) — standard SQL used throughout, one connection string change at migration time.

#### `OQ-002` — LLM selection: commercial API (Claude / GPT-4) `[RESOLVED]`

**RESOLVED.** Commercial LLM API (Claude or GPT-4). Narration tasks are reasoning tasks, not domain-recall. Frontier model + prompting beats FinGPT on these with zero GPU overhead. LLM cost cap: $5/day (LLM-005). FinGPT revisit trigger: signal volume >500/day or air-gapped deployment.

#### `OQ-003` — Crypto execution: Alpaca (Phase 3), Kraken deferred (Phase 4+) `[RESOLVED]`

**RESOLVED.** Phase 3 crypto via Alpaca (BTC/ETH/~30 coins, same SDK, unified P&L). Dedicated exchange (Kraken) deferred to Phase 4+. Trigger: strategy requires derivatives, perpetuals, or broader altcoin universe.

#### `OQ-004` — MFA-SVR inclusion: excluded `[RESOLVED]`

**RESOLVED.** MFA-SVR excluded. XGBoost + Transfer Voting achieves R²=0.248 — the ASEF best. MFA-SVR adds 10–50× slower training with no measurable ceiling to hit. Revisit trigger: directional accuracy plateaus below 52% for 3 consecutive months despite retraining.

#### `OQ-005` — Sentiment data architecture — 8-source multi-layer stack `[RESOLVED]`

**RESOLVED.** Final stack across 4 signal layers:  
  
**News (FinBERT-scored):** Alpaca News API (free, Benzinga-powered) + Finnhub news endpoint (free fallback) + Finnhub social sentiment endpoint (free, aggregated).  
**Social:** StockTwits (free) + Reddit PRAW (free) + Grok 4.1 Fast x\_search (~$0.05/day, the only viable route to real-time X/Twitter data).  
**Retail attention:** Google Trends via pytrends-modern (free; replaces archived pytrends library).  
**Macro sentiment:** Fear & Greed Index via alternative.me (free).  
  
All text scored by FinBERT locally. Grok provides X signal only — narration uses Claude Haiku / GPT-4o mini. Total cost: ~$0.15/day (~$4.50/month) for both LLM layers combined. All sources abstracted behind interface — any single source can be dropped with zero strategy code changes.

#### `OQ-006` — Singapore timezone Mode 1 operational model `[RESOLVED]`

**RESOLVED.** US market hours = 9:30 PM–4:00 AM SGT. Staged signal queue (OPS-001): pre-market signals staged and reviewed at 9:25 PM SGT before session opens; intraday signals sent via Telegram with 30-minute confirmation window; expired signals discarded, never auto-executed. Signals displayed ranked by DA clearance score — no hard cap on staged signal count. Operator decides how many to act on; the 1% risk rule and 3% circuit breaker are the real execution governors. Remote Telegram kill switch available 24/7.

#### `OQ-007` — IBKR cloud deployment architecture `[RESOLVED]`

**RESOLVED.** IBKR requires IB Gateway (headless) as a persistent process — incompatible with serverless architectures. Phase 3 cloud deployment: persistent VPS (AWS EC2 t3.small or equivalent). IB Gateway runs in Docker container on the VPS alongside APEX's FastAPI service. Port 4001 (live) / 4002 (paper). Docker restart policy: always. Heartbeat monitor checks connectivity every 60 seconds. Do not design Phase 3 for serverless — design for persistent VPS from the start.

#### `OQ-008` — Devil's Advocate data sources `[RESOLVED]`

**RESOLVED.** See SAFE-006 for full spec. Summary: options skew and volume/OI anomaly both via IBKR options chain through ib\_insync (free, Phase 3+ when IB Gateway already connected — Tradier removed); short interest via FINRA (free, 2-week lag); social crowding via Reddit PRAW mention volume (free) and Grok x\_search (already paid). Unusual Whales excluded permanently — dark pool prints accepted as a gap, covered by 5 remaining crowding inputs.

#### `OQ-009` — Database abstraction layer and migration strategy `[RESOLVED]`

**RESOLVED.** All DB access routes through a thin Python repository layer from Phase 1. Standard SQL-92 types and syntax only — no DuckDB-specific functions in production queries. At Phase 3, TimescaleDB replaces DuckDB by changing the connection string and repository backend — zero strategy or signal code changes required. See INF-010 for full specification.

#### `OQ-010` — Total system cost — fully costed per phase `[RESOLVED]`

**RESOLVED.** All components costed:  
  
**Phase 1–2: $0/month.** Entire stack free — Alpaca, DuckDB, FinBERT, Alpaca News API, Finnhub, StockTwits, Reddit PRAW, Google Trends (pytrends-modern), Fear & Greed, FINRA (free OAuth credentials), all OSS tooling. Tradier removed — not required.  
  
**Phase 3: ~$20–30/month.** Persistent VPS ($15–20/month) + LLM costs: Claude Haiku narration (~$3/month) + Grok x\_search X sentiment (~$1.50/month). Total LLM: ~$4.50/month. IBKR options chain for volume/OI anomaly detection is free via the already-connected IB Gateway.  
  
**Phase 4: ~$20–30/month.** No new costs added. Phase 4 builds the DA agent layer using data sources already live from Phase 3. The system cost is flat from Phase 3 onwards.  
  
**Permanently excluded:** Benzinga Pro ($99/month — free via Alpaca), Polygon.io ($79/month — free via Finnhub), RavenPack ($10K+/year), Twitter/X direct API ($200+/month — replaced by Grok x\_search), Unusual Whales ($50/month — dark pool prints accepted as gap, volume/OI anomaly covered by IBKR options chain for free).

> **All decisions resolved as of v1.0**

All architectural decisions, pre-phase blockers, cost questions, and sentiment architecture choices are fully resolved. The system runs at $0/month through Phase 2 and ~$20–30/month from Phase 3 onwards — permanently. No cost increases at Phase 4. Immediate next action: begin Phase 1 — scaffold the project structure with DB abstraction layer (INF-010), stand up DuckDB warehouse using standard SQL (including the new trends\_signals and macro\_sentiment tables), connect the Alpaca WebSocket feed, initialise python-dotenv, install FinBERT via HuggingFace transformers, set up the Telegram bot foundation, and wire the Google Trends and Fear & Greed polling jobs before any trading logic is written.