# Requirements: APEX

**Defined:** 2026-04-03
**Core Value:** Consistent, rules-enforced capital preservation — the system is the discipline, and every layer of ML complexity exists to produce one clean output: trade or no trade, and at what size.

## v1 Requirements

### Infrastructure

- [x] **INF-01**: System provides a DuckDB OLAP warehouse with Snowflake schema (internal_factors, external_factors, sentiment_signals, trends_signals, macro_sentiment, signal_log tables) using standard SQL-92 types only
- [x] **INF-02**: All database access routes through a repository abstraction layer — no raw SQL scattered in strategy code; migration to TimescaleDB requires only a connection string change (INF-010)
- [x] **INF-03**: System ingests real-time US equity data via Alpaca WebSocket (SIP feed) with exponential-backoff reconnect and yfinance fallback on disconnect
- [x] **INF-04**: System bulk-loads historical daily OHLCV via Alpaca (5+ years) supplemented by yfinance one-time backfill for pre-2020 data; all data stored in DuckDB, never re-fetched
- [x] **INF-05**: System applies Z-score normalisation to all numerical features; parameters fitted on training window and frozen for inference, refit each retraining cycle
- [x] **INF-06**: System applies ICA + Wavelet denoising as a batch preprocessing step on training data (not at inference time)
- [x] **INF-07**: System reduces feature multicollinearity via VIF analysis and correlation thresholding before model training
- [x] **INF-08**: System runs walk-forward backtesting with 252-day training window, 63-day test window, 21-day step size, minimum 4 test periods; results reported as aggregate across all windows with 0.025% commission baked in
- [x] **INF-09**: All API keys and secrets accessed via python-dotenv config interface; .env excluded from version control; abstraction layer allows migration to AWS Secrets Manager at Phase 3 without code changes
- [x] **INF-10**: System displays informational PDT counter (rolling 5-day day trades used) in Mode 1 Advisory — display only, no enforcement

### Sentiment Pipeline

- [x] **SENT-01**: System collects and scores news sentiment from Alpaca News API (Benzinga-powered) and Finnhub news + social endpoints using FinBERT locally; outputs per-ticker polarity score at session open
- [x] **SENT-02**: System collects StockTwits bull/bear ratios and Reddit PRAW posts (r/wallstreetbets, r/stocks, r/options, r/investing — top 25–50 posts per session) and scores via FinBERT locally
- [x] **SENT-03**: System queries Grok 4.1 Fast x_search once per ticker per session for X/Twitter sentiment summary and directional score (~$0.05/day)
- [x] **SENT-04**: System polls Google Trends via pytrends-modern once per session per ticker with 2-second delays and built-in retry/backoff; stores 7-day delta in trends_signals table
- [x] **SENT-05**: System polls Fear & Greed Index (alternative.me) once per session; stores score in macro_sentiment table; Extreme Greed >75 adds +0.05 DA penalty; Extreme Fear <25 suppresses new bullish entries
- [x] **SENT-06**: All sentiment sources abstracted behind interface layer — any single source failure causes composite score to recompute from remaining sources with re-normalised weights; all sources timestamped and written to sentiment_signals table on ingest

### Alerting

- [x] **ALRT-01**: System sends Telegram CRITICAL alerts for: daily circuit breaker triggered, MDD system halt, Alpaca WebSocket disconnect, LLM API failure, Mode 2 execution error
- [x] **ALRT-02**: System sends Telegram WARNING alerts for: sentiment T+60 advisory, regime shift detected, retraining triggered, model rollback initiated, DA veto rate outside 15–40% band for 5 consecutive days
- [x] **ALRT-03**: System sends Telegram INFO alerts for: session open summary (staged signals ready), daily P&L at 16:05 ET, weekly performance digest on Sunday
- [x] **ALRT-04**: Operator can send /halt via Telegram to immediately suspend all signal generation and order placement without closing existing positions; /status returns open positions, daily P&L, and active mode

### Regime Classification

- [x] **REG-01**: System classifies market regime at session open into one of 5 states using VIX level, 20-day ATR percentile (vs 252-day history), and 30-day rolling autocorrelation (Ljung-Box test): Trending-Bullish, Trending-Bearish, Range-Bound, High-Volatility, Macro-Shock
- [x] **REG-02**: In Macro-Shock regime (VIX > 35), system lowers DA veto threshold to 0.45 and freezes new positions pending operator review

### Modeling

- [x] **MDL-01**: System trains ensemble base layer of Random Forest, XGBoost, LightGBM, AdaBoost, and Decision Tree on normalised features
- [x] **MDL-02**: System produces final predictions via stacking (linear meta-model on 5-fold CV meta-features) and blending (held-out validation set weights); blending is default for live trading
- [x] **MDL-03**: System computes DTW transfer weights (w_i = 1/d_i) over 63-day rolling window from source stocks (AAPL, MSFT, GOOG) to transfer targets (TSLA, NVDA, AMD, AVGO, META, ORCL); minimum weight floor 0.05
- [x] **MDL-04**: System uses MA_Diff (5-day MA difference) as primary prediction target and EMA_Diff as secondary; Close_Diff not used as primary signal
- [x] **MDL-05**: All model versions tracked in MLflow; monthly scheduled retraining on first Sunday (252-day rolling window); new model promoted only if walk-forward R² ≥ current production; auto-rollback if new model underperforms in first 21 live trading days
- [x] **MDL-06**: DTW weights recomputed monthly (aligned with retraining) and within 24 hours on regime shift detection for affected tickers
- [x] **MDL-07**: Event-triggered retraining initiated within 24 hours if: VIX > 30 for 3 consecutive days, regime shift persisting 5+ sessions, or rolling 21-day directional accuracy < 50%

### Strategies

- [x] **STR-01**: Opening Range Breakout strategy executes in Trending regimes only — breakout above/below first 5-minute candle high/low with volume confirmation at 1.5× 20-day average volume for same 5-minute window
- [x] **STR-02**: Break and Retest strategy executes in Trending and High-Volatility regimes — entry on pullback to broken level; supply/demand zones derived from 20-day volume profile
- [x] **STR-03**: Sentiment-Driven Momentum strategy fires only when 4 of 5 directional sentiment sources agree (Alpaca News FinBERT, Finnhub social, StockTwits, Reddit PRAW, Grok x_search); hard-kill at T+108 minutes regardless of P&L; not active in Range-Bound or Macro-Shock; degraded gate (majority-of-available + mandatory +0.10 DA penalty) when fewer than 3 sources return valid scores

### Execution & Operations

- [x] **OPS-01**: System stages all qualifying pre-market signals at 4:00–9:25 AM ET with full context (entry, stop, target, position size, DA score, LLM narrative) for operator review at 9:25 PM SGT before session opens; signals ranked by DA clearance score (lowest penalty first)
- [x] **OPS-02**: Intraday signals (ORB, B&R) routed via Telegram with 30-minute confirmation window; expired unconfirmed signals discarded and logged — never auto-executed under any circumstances
- [x] **OPS-03**: Mode 1 Advisory is permanent default — no order submitted without explicit operator confirmation; confirmation screen displays entry, stop, target, position size, DA score, regime state, LLM narrative

### LLM Intelligence

- [ ] **LLM-01**: System generates 3–5 sentence plain-language narrative per trade signal via Claude Haiku 4.5 or GPT-4o mini — what the model saw, why it triggered, macro context, primary risk; narrative logged in audit log and displayed in Mode 1 confirmation screen
- [ ] **LLM-02**: LLM agent classifies Benzinga news events as Low/Medium/High/Halt severity; High triggers manual review gate before new positions; Halt freezes new execution and sends Telegram alert
- [ ] **LLM-03**: LLM layer enforces sentiment alpha decay — T+60 advisory displayed to operator; T+108 triggers automatic close instruction regardless of P&L (hardcoded, not configurable)
- [ ] **LLM-04**: System meters LLM API cost per session; suspends narration and Grok x_search for remainder of session if $5/day hard cap reached; operator notified via Telegram; 24-hour response caching for identical ticker + regime + signal-type combinations

### Safety & Risk

- [ ] **SAFE-01**: Devil's Advocate adversarial agent evaluates every signal before execution with 4-component penalty score: source credibility (0–0.3) + counterfactual simulation on prior 30-day signal log (0–0.25) + crowding assessment (0–0.25) + regime fit (0–0.2)
- [ ] **SAFE-02**: DA veto threshold hardcoded at 0.6 (0.45 in Macro-Shock); vetoed trades logged with full sub-scores and veto reason; threshold only adjustable via deliberate config change with 24-hour cooldown
- [ ] **SAFE-03**: All positions sized at (account_equity × 0.01) / (entry_price − stop_loss_price); fractional shares used for precise execution; cannot be overridden by any other layer
- [ ] **SAFE-04**: Signals generated in middle 50% of rolling 20-day amplitude distribution are discarded; execution only in upper/lower 25%; relaxed to 35%/35% in low-vol regimes (ATR < 0.5%) with mandatory operator flag
- [ ] **SAFE-05**: System monitors algorithmic contribution to each security's daily volume; throttles when approaching 10% ceiling
- [ ] **SAFE-06**: DA crowding assessment uses: IBKR options chain (put/call ratio, IV skew, volume/OI anomaly — Phase 3+ when IB Gateway connected), FINRA bi-monthly short interest (free), Reddit PRAW mention volume, Grok x_search crowding signal, Google Trends 7-day delta, Fear & Greed extreme greed overlay
- [ ] **SAFE-07**: JSONL audit log written atomically per event with fields: signal_id, event_type, timestamp, ticker, strategy_type, regime_state, da_penalty_score, da_sub_scores, veto_decision, veto_reason, operator_confirmed, entry_price, stop_loss, target, position_size_usd, llm_narrative, exit_price, exit_reason, pnl_usd; 2-year retention

### Risk Rules

- [ ] **RISK-01**: Daily circuit breaker halts all trading when realised + unrealised loss exceeds 3% of account equity; counter resets at 00:00 ET; Telegram CRITICAL alert fired immediately
- [ ] **RISK-02**: Maximum 3 open positions with Pearson correlation >0.7 at any time; DTW similarity scores supplement Pearson for correlation check
- [ ] **RISK-03**: Maximum 40% of portfolio notional in any single GICS sector at any time
- [ ] **RISK-04**: 15% maximum drawdown triggers system-level halt pending operator strategy review

### Trade Execution Gates

- [ ] **EXE-01**: Price must be in top or bottom 25% of rolling 20-day amplitude distribution before execution (noise zone signals discarded, not queued)
- [ ] **EXE-02**: MA_Diff or EMA_Diff prediction must be directionally aligned with OBV volume trend; divergence blocks execution
- [ ] **EXE-03**: DA penalty score must be below 0.6 (0.45 in Macro-Shock) before execution; blocked signals not retried with the same signal
- [ ] **EXE-04**: Strategy type must match current MDL-006 regime classification before DA check (ORB blocked in Range-Bound; mean-reversion blocked in Trending)

### Cloud & Infrastructure (Phase 3+)

- [ ] **CLOUD-01**: APEX deployed on persistent VPS (not serverless); IB Gateway (headless) runs in Docker alongside FastAPI service; Docker restart policy set to always; heartbeat monitor checks IB Gateway connectivity every 60 seconds
- [ ] **CLOUD-02**: IBKR integration via ib_insync; IB Gateway port 4001 (live) / 4002 (paper); Docker restart on crash; Telegram CRITICAL on disconnect; Phase 3 options/forex strategies suspended on IB Gateway loss
- [ ] **CLOUD-03**: TimescaleDB replaces DuckDB via INF-010 abstraction layer; migration = one connection string change, zero strategy code changes
- [ ] **CLOUD-04**: AWS Secrets Manager replaces python-dotenv via INF-009 abstraction layer; migration = one config change, zero strategy code changes

### Mode 2 Autonomous Unlock

- [ ] **AUTO-01**: Mode 2 Autonomous unlock gate requires: Phase 4 fully complete, minimum 3 months paper trading, Sharpe ratio >1.2, directional accuracy >52%; must be enabled manually per session; never auto-starts on boot
- [ ] **AUTO-02**: In Mode 2, PDT rolling 5-day counter enforced at infrastructure level before every intraday order on sub-$25k Alpaca accounts

### Web Dashboard

- [ ] **DASH-01**: FastAPI backend exposes REST/WebSocket endpoints over DuckDB; dashboard displays live P&L, open positions, and trade log with real-time updates (no page reload)
- [ ] **DASH-02**: Sentiment scores, regime state, and DA scores are visible per-session and per-ticker on the dashboard
- [ ] **DASH-03**: Halt, status, and system health controls are accessible from the UI with the same effect as Telegram commands

### Observability

- [ ] **OBS-01**: Redis manages live state in Phase 4; Prometheus + Grafana provide system observability dashboard

## v2 Requirements

### Extended Asset Classes

- **V2-01**: Crypto trading via Alpaca (BTC/ETH/~30 coins) — Phase 3 stretch goal
- **V2-02**: Forex trading via IBKR (major pairs) — Phase 4+
- **V2-03**: Commodities trading via IBKR (Gold, Oil) — Phase 4+

### Advanced ML

- **V2-04**: HMM-based regime detection upgrade — if rule-based MDL-006 accuracy proves insufficient after live deployment
- **V2-05**: MFA-SVR model inclusion — only if directional accuracy plateaus below 52% for 3 consecutive months despite retraining
- **V2-06**: FinGPT integration — if signal volume exceeds 500/day or air-gapped deployment required

### Advanced Infrastructure

- **V2-07**: Dedicated Kraken exchange integration — if strategy requires derivatives, perpetuals, or broader altcoin universe
- **V2-08**: moomoo integration for cost-optimised options — after options strategies mature in Phase 3

## Out of Scope

| Feature | Reason |
|---------|--------|
| HK Equities | Deferred indefinitely; moomoo available if needed in future |
| Unusual Whales / dark pool prints | No viable free source; FINRA 2-week lag too stale; excluded permanently |
| Serverless architecture | Incompatible with IB Gateway persistent process requirement |
| TWS GUI for IBKR | IB Gateway headless only; TWS incompatible with Docker/cloud |
| Benzinga Pro ($99/month) | Identical feed available free via Alpaca News API |
| Polygon.io ($79/month) | Replaced by Finnhub free tier |
| X/Twitter direct API ($200+/month) | Replaced by Grok x_search at ~$1.50/month |
| RavenPack ($10K+/year) | Institutional pricing, not viable for solo operator |
| Tradier brokerage account | IBKR options chain covers put/call ratio + IV skew + volume/OI anomaly at zero additional cost |
| Real-time user-facing web dashboard | Telegram bot covers all operator interaction needs; no browser UI required |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| INF-01 | Phase 1 | Complete |
| INF-02 | Phase 1 | Complete |
| INF-03 | Phase 1 | Complete |
| INF-04 | Phase 1 | Complete |
| INF-05 | Phase 1 | Complete |
| INF-06 | Phase 1 | Complete |
| INF-07 | Phase 1 | Complete |
| INF-08 | Phase 1 | Complete |
| INF-09 | Phase 1 | Complete |
| INF-10 | Phase 1 | Complete |
| ALRT-01 | Phase 1 | Complete |
| ALRT-02 | Phase 1 | Complete |
| ALRT-03 | Phase 1 | Complete |
| ALRT-04 | Phase 1 | Complete |
| SENT-01 | Phase 2 | Complete |
| SENT-02 | Phase 2 | Complete |
| SENT-03 | Phase 2 | Complete |
| SENT-04 | Phase 2 | Complete |
| SENT-05 | Phase 2 | Complete |
| SENT-06 | Phase 2 | Complete |
| REG-01 | Phase 3 | Complete |
| REG-02 | Phase 3 | Complete |
| MDL-01 | Phase 3 | Complete |
| MDL-02 | Phase 3 | Complete |
| MDL-03 | Phase 3 | Complete |
| MDL-04 | Phase 3 | Complete |
| MDL-05 | Phase 3 | Complete |
| MDL-06 | Phase 3 | Complete |
| MDL-07 | Phase 3 | Complete |
| STR-01 | Phase 3 | Complete |
| STR-02 | Phase 3 | Complete |
| STR-03 | Phase 3 | Complete |
| OPS-01 | Phase 3 | Complete |
| OPS-02 | Phase 3 | Complete |
| OPS-03 | Phase 3 | Complete |
| LLM-01 | Phase 4 | Pending |
| LLM-02 | Phase 4 | Pending |
| LLM-03 | Phase 4 | Pending |
| LLM-04 | Phase 4 | Pending |
| CLOUD-01 | Phase 4 | Pending |
| CLOUD-02 | Phase 4 | Pending |
| CLOUD-03 | Phase 4 | Pending |
| CLOUD-04 | Phase 4 | Pending |
| SAFE-01 | Phase 5 | Pending |
| SAFE-02 | Phase 5 | Pending |
| SAFE-03 | Phase 5 | Pending |
| SAFE-04 | Phase 5 | Pending |
| SAFE-05 | Phase 5 | Pending |
| SAFE-06 | Phase 5 | Pending |
| SAFE-07 | Phase 5 | Pending |
| RISK-01 | Phase 5 | Pending |
| RISK-02 | Phase 5 | Pending |
| RISK-03 | Phase 5 | Pending |
| RISK-04 | Phase 5 | Pending |
| EXE-01 | Phase 5 | Pending |
| EXE-02 | Phase 5 | Pending |
| EXE-03 | Phase 5 | Pending |
| EXE-04 | Phase 5 | Pending |
| DASH-01 | Phase 6 | Pending |
| DASH-02 | Phase 6 | Pending |
| DASH-03 | Phase 6 | Pending |
| AUTO-01 | Phase 7 | Pending |
| AUTO-02 | Phase 7 | Pending |
| OBS-01 | Phase 7 | Pending |

**Coverage:**
- v1 requirements: 64 total
- Mapped to phases: 64
- Unmapped: 0 ✓

---
*Requirements defined: 2026-04-03*
*Last updated: 2026-04-03 after initial definition*
