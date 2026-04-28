# Roadmap: APEX — Autonomous Personal Execution Assistant

## Overview

APEX is built in seven phases that follow a strict dependency chain: first the data plumbing and alerting foundation, then the sentiment pipeline that feeds it, then the regime classifier and ML ensemble that produces signals, then the cloud deployment and LLM intelligence layer that makes it production-grade, then the safety and risk enforcement layer that makes it trustworthy, then a web dashboard for full observability before going autonomous, and finally the autonomous unlock gate that lets Mode 2 operate. Nothing executes autonomously until the full stack is proven safe.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Data Infrastructure** - DuckDB warehouse, Alpaca ingest, preprocessing pipelines, backtesting harness, secrets management, Telegram alerting foundation (completed 2026-04-08)
- [x] **Phase 2: Sentiment Pipeline** - All 8 sentiment sources scored locally by FinBERT, resilience layer, composite score with re-normalisation on source failure (completed 2026-04-22)
- [x] **Phase 3: Logic Engine** - Regime classifier, ML ensemble + transfer learning, all three strategies, staged signal queue and Mode 1 confirmation flow (completed 2026-04-27)
- [ ] **Phase 4: Intelligence Layer** - LLM narration, event severity classification, sentiment decay enforcement, LLM cost cap; cloud VPS deploy, IBKR integration, DB and secrets migration
- [ ] **Phase 5: Safety Layer** - Devil's Advocate adversarial agent, DA veto threshold, position sizing enforcement, amplitude zone filter, volume ceiling, full JSONL audit log, all risk rules, all execution gates
- [ ] **Phase 6: Web Dashboard** - FastAPI + React dashboard: real-time P&L, positions, trade log, sentiment scores, system health, Telegram command equivalents
- [ ] **Phase 7: Autonomous Unlock** - Mode 2 unlock gate, PDT enforcement, Redis state management, Prometheus + Grafana observability

## Phase Details

### Phase 1: Data Infrastructure
**Goal**: A fully operational local data layer — warehouse, live ingest, historical data, all preprocessing pipelines, walk-forward backtesting harness, secrets management, and Telegram alerting — is running and verified end-to-end in paper trading
**Depends on**: Nothing (first phase)
**Requirements**: INF-01, INF-02, INF-03, INF-04, INF-05, INF-06, INF-07, INF-08, INF-09, INF-10, ALRT-01, ALRT-02, ALRT-03, ALRT-04
**Success Criteria** (what must be TRUE):
  1. Operator can query the DuckDB warehouse and see populated OHLCV data across all six schema tables with no raw SQL outside the repository layer
  2. Alpaca WebSocket stream connects, ingests real-time ticks, and auto-reconnects with exponential backoff; yfinance fallback activates on disconnect
  3. Historical bulk load completes without re-fetching already-stored records; pre-2020 gap is filled via yfinance one-time backfill
  4. Walk-forward backtest runs a minimum of 4 test periods and returns aggregate performance metrics with 0.025% commission baked in
  5. Telegram bot delivers CRITICAL, WARNING, and INFO alerts to the operator channel; /halt and /status commands respond correctly
**Plans**: 7 plans

Plans:
- [x] 01-01-PLAN.md — Project scaffold: package layout, config, Makefile, secrets abstraction
- [ ] 01-02-PLAN.md — DuckDB schema (6 tables) and repository abstraction layer
- [ ] 01-03-PLAN.md — Telegram alerting foundation: send_alert, /halt, /status, severity routing
- [ ] 01-04-PLAN.md — Data ingest: Alpaca WebSocket with exponential backoff + historical bulk load
- [ ] 01-05-PLAN.md — Preprocessing pipeline: Z-score, ICA+Wavelet denoising, VIF feature selection
- [ ] 01-06-PLAN.md — Walk-forward backtest harness, PDT counter, session entrypoint (main.py)
- [ ] 01-07-PLAN.md — Gap closure: APScheduler daily P&L and weekly digest alerts (ALRT-03)

### Phase 2: Sentiment Pipeline
**Goal**: All eight sentiment sources are collected, scored by FinBERT locally, and persisted to the warehouse each session; composite score degrades gracefully when any source fails
**Depends on**: Phase 1
**Requirements**: SENT-01, SENT-02, SENT-03, SENT-04, SENT-05, SENT-06
**Success Criteria** (what must be TRUE):
  1. At session open, per-ticker polarity scores from Alpaca News, Finnhub news, Finnhub social, StockTwits, and Reddit PRAW are written to sentiment_signals with timestamps
  2. Grok x_search returns a directional score per ticker per session and is stored; cost stays near $0.05/day
  3. Google Trends 7-day delta and Fear & Greed score are stored in their respective tables each session; Extreme Fear suppresses bullish entries, Extreme Greed adds +0.05 DA penalty
  4. When any single source fails, the composite score recomputes from remaining sources with re-normalised weights; no source failure causes a session abort
**Plans**: 5 plans

Plans:
- [x] 02-01-PLAN.md — Foundation: FinBERT singleton, SentimentCollector protocol, Settings extension, requirements.txt
- [ ] 02-02-PLAN.md — News collectors: Alpaca News, Finnhub news, Finnhub social (SENT-01)
- [ ] 02-03-PLAN.md — Social collectors: StockTwits, Reddit PRAW with asyncpraw (SENT-02)
- [x] 02-04-PLAN.md — Auxiliary collectors: Grok x_search, Google Trends, Fear & Greed (SENT-03, SENT-04, SENT-05)
- [ ] 02-05-PLAN.md — Pipeline orchestrator + main.py wiring: collect_all_sentiment() (SENT-06)

### Phase 3: Logic Engine
**Goal**: The regime classifier, ML ensemble with DTW transfer voting, and all three trading strategies are operational; qualifying signals are staged pre-session and routed to the operator via Telegram for Mode 1 confirmation
**Depends on**: Phase 2
**Requirements**: REG-01, REG-02, MDL-01, MDL-02, MDL-03, MDL-04, MDL-05, MDL-06, MDL-07, STR-01, STR-02, STR-03, OPS-01, OPS-02, OPS-03
**Success Criteria** (what must be TRUE):
  1. System classifies regime into one of 5 states at session open; Macro-Shock lowers DA threshold to 0.45 and freezes new positions
  2. Ensemble (RF, XGBoost, LightGBM, AdaBoost, Decision Tree) produces blended predictions via stacking and blending; all model versions are tracked in MLflow with auto-rollback on underperformance
  3. DTW transfer weights are computed for the 9 target tickers over a 63-day rolling window and recomputed within 24 hours of a regime shift
  4. ORB, B&R, and Sentiment-Driven Momentum strategies fire only in their allowed regimes; STR-03 hard-kills at T+108 minutes regardless of P&L
  5. Staged signal queue populates by 9:25 AM ET with full context (entry, stop, target, size, DA score, regime); intraday signals route via Telegram with a 30-minute confirmation window; no signal executes without explicit operator confirmation
**Plans**: 5 plans

Plans:
- [ ] 03-01-PLAN.md — Foundation: RegimeClassifier, StrategySignal types, repository signal-state methods
- [ ] 03-02-PLAN.md — ML ensemble: RF/XGBoost/LightGBM/AdaBoost/DT with stacking + blending, MLflow manager
- [ ] 03-03-PLAN.md — DTW transfer weights over 63-day rolling window, event-triggered retraining checks
- [ ] 03-04-PLAN.md — ORB, Break-and-Retest, Sentiment-Driven Momentum strategy classes
- [x] 03-05-PLAN.md — Signal queue, Telegram inline keyboard confirmation, run_session() Phase 3 wiring

### Phase 4: Intelligence Layer
**Goal**: LLM narration, event classification, and sentiment decay enforcement are live; the system runs on a persistent VPS with IBKR connected via IB Gateway in Docker; TimescaleDB and AWS Secrets Manager replace their local equivalents via a single configuration swap each
**Depends on**: Phase 3
**Requirements**: LLM-01, LLM-02, LLM-03, LLM-04, CLOUD-01, CLOUD-02, CLOUD-03, CLOUD-04
**Success Criteria** (what must be TRUE):
  1. Every trade signal carries a 3-5 sentence plain-language narrative (what model saw, why it triggered, macro context, primary risk) visible on the Mode 1 confirmation screen and in the audit log
  2. Benzinga news events are classified as Low/Medium/High/Halt; High triggers manual review gate; Halt freezes new execution and fires Telegram CRITICAL alert
  3. LLM session spend is metered; narration and Grok x_search are suspended for the remainder of the session when $5/day is reached; operator is notified
  4. IB Gateway is running in Docker on the VPS, reconnects automatically on crash, and sends Telegram CRITICAL on disconnect; IBKR options chain data feeds the DA crowding assessment
  5. TimescaleDB is active with zero strategy code changes (one connection string swap); AWS Secrets Manager is active with zero code changes (one config change)
**Plans**: TBD

### Phase 5: Safety Layer
**Goal**: Every signal passes through the Devil's Advocate adversarial agent; position sizing, amplitude filter, volume ceiling, and all risk rules are enforced; every event is atomically written to the JSONL audit log; the system halts correctly on circuit breaker or MDD breach
**Depends on**: Phase 4
**Requirements**: SAFE-01, SAFE-02, SAFE-03, SAFE-04, SAFE-05, SAFE-06, SAFE-07, RISK-01, RISK-02, RISK-03, RISK-04, EXE-01, EXE-02, EXE-03, EXE-04
**Success Criteria** (what must be TRUE):
  1. Every signal receives a DA penalty score (0–1) with all four sub-components logged; signals above 0.6 (or 0.45 in Macro-Shock) are vetoed with reason recorded and never retried
  2. Position size is always (equity × 0.01) / (entry − stop) using fractional shares; no other layer can alter it
  3. Daily circuit breaker halts all trading and fires Telegram CRITICAL when realised + unrealised loss exceeds 3% of equity; 15% MDD triggers system-level halt
  4. Correlation limit (max 3 positions with Pearson >0.7) and sector concentration ceiling (40% max per GICS sector) block new entries that would violate them
  5. Every event is written atomically to the JSONL audit log with all required fields; no event is missing or partially written; 2-year retention enforced
**Plans**: TBD

### Phase 6: Web Dashboard
**Goal**: A FastAPI + React web dashboard provides full real-time visibility into APEX — P&L, open positions, trade history, sentiment scores, regime state, system health — and exposes all Telegram command equivalents as UI controls
**Depends on**: Phase 5
**Requirements**: DASH-01, DASH-02, DASH-03
**Success Criteria** (what must be TRUE):
  1. Dashboard displays live P&L, open positions, and trade log sourced from DuckDB; data refreshes without page reload
  2. Sentiment scores, regime state, and DA scores are visible per-session and per-ticker
  3. Halt, status, and system health controls are accessible from the UI with the same effect as Telegram commands
**Plans**: TBD

### Phase 7: Autonomous Unlock
**Goal**: The Mode 2 unlock gate enforces all preconditions; PDT enforcement protects sub-$25k accounts; Redis manages live state; Prometheus and Grafana provide system observability — the system is fully production-hardened
**Depends on**: Phase 6
**Requirements**: AUTO-01, AUTO-02, OBS-01
**Success Criteria** (what must be TRUE):
  1. Mode 2 cannot be enabled unless Phase 5 is complete, minimum 3 months of paper trading has elapsed, Sharpe ratio exceeds 1.2, and directional accuracy exceeds 52%; it never auto-starts on boot
  2. On sub-$25k Alpaca accounts in Mode 2, every intraday order is blocked by PDT enforcement if the rolling 5-day day-trade counter would be exceeded
  3. Prometheus metrics and Grafana dashboard are live; system health, signal throughput, and P&L are observable without needing to read logs directly
**Plans**: TBD

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6 → 7

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Data Infrastructure | 7/7 | Complete   | 2026-04-10 |
| 2. Sentiment Pipeline | 5/5 | Complete   | 2026-04-22 |
| 3. Logic Engine | 5/5 | Complete   | 2026-04-27 |
| 4. Intelligence Layer | 0/TBD | Not started | - |
| 5. Safety Layer | 0/TBD | Not started | - |
| 6. Web Dashboard | 0/TBD | Not started | - |
| 7. Autonomous Unlock | 0/TBD | Not started | - |
