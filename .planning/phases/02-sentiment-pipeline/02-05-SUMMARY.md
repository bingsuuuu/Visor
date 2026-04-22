---
phase: 02-sentiment-pipeline
plan: "05"
subsystem: sentiment
tags: [asyncio, structlog, finbert, sentiment, pipeline, orchestrator]

# Dependency graph
requires:
  - phase: 02-sentiment-pipeline plans 01-04
    provides: All 8 collector classes (AlpacaNews, FinnhubNews, FinnhubSocial, StockTwits, Reddit, GrokXSearch, GoogleTrends, FearGreed) implementing SentimentCollector Protocol
  - phase: 01-data-infrastructure
    provides: ApexRepository with upsert_sentiment_signal, upsert_trends_signal, upsert_macro_sentiment
provides:
  - collect_all_sentiment(tickers, repo, settings, cfg) orchestrator coroutine in pipeline.py
  - All 8 collectors exported from apex.sentiment.collectors package
  - Sentiment collection wired into main.py run_session() at session open
affects: [03-logic-engine, 06-web-dashboard]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "asyncio.gather(return_exceptions=True) for per-ticker concurrent source collection"
    - "Sequential ticker loop with concurrent source fan-out within each ticker"
    - "Deferred import inside run_session() body (consistent with existing main.py style)"
    - "_build_collectors() factory guards on API key presence before instantiating collectors"

key-files:
  created:
    - src/apex/sentiment/pipeline.py
  modified:
    - src/apex/sentiment/collectors/__init__.py
    - src/apex/main.py

key-decisions:
  - "Fear & Greed collected once per session (not per ticker) — written to macro_sentiment, not composite"
  - "Google Trends runs concurrently with the 6 sentiment sources within each ticker's asyncio.gather call"
  - "Composite score NOT materialised in pipeline — Phase 3 queries sentiment_signals rows directly at decision time"
  - "_build_collectors() guards tickers_list[0] access with empty-list check to prevent IndexError on empty watchlist"

patterns-established:
  - "Pipeline fan-out: sequential ticker loop, concurrent source gather per ticker"
  - "Graceful degradation: missing API keys skip collectors at init; exceptions/None results skip DB writes; never abort session"

requirements-completed: [SENT-06]

# Metrics
duration: 5min
completed: 2026-04-22
---

# Phase 2 Plan 05: Sentiment Pipeline Orchestrator Summary

**Asyncio orchestrator wiring all 8 collectors into collect_all_sentiment() with sequential ticker loop, per-ticker concurrent gather, and graceful degradation — full sentiment pipeline functional end-to-end**

## Performance

- **Duration:** ~5 min
- **Started:** 2026-04-22T09:43:09Z
- **Completed:** 2026-04-22T09:48:00Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments
- Created `src/apex/sentiment/pipeline.py` with `collect_all_sentiment()` orchestrator coroutine
- Updated `collectors/__init__.py` to export all 8 collectors (was only exporting 3)
- Wired sentiment collection into `main.py` `run_session()` after session open alert using deferred import pattern
- All 49 Phase 1 tests continue to pass; dry-run exits cleanly

## Task Commits

Each task was committed atomically:

1. **Task 1: pipeline.py — collect_all_sentiment() orchestrator** - `2339763` (feat)
2. **Task 2: Wire sentiment collection into main.py run_session()** - `f3b16af` (feat)

**Plan metadata:** pending (docs: complete plan)

## Files Created/Modified
- `src/apex/sentiment/pipeline.py` — collect_all_sentiment() orchestrator; _build_collectors() factory; _collect_ticker() per-ticker concurrent gather
- `src/apex/sentiment/collectors/__init__.py` — now exports all 8 collectors (added StockTwits, Reddit, GrokXSearch, GoogleTrends, FearGreed)
- `src/apex/main.py` — wired collect_all_sentiment() call into run_session() at session open, deferred import pattern

## Decisions Made
- Fear & Greed collected once per session (not per ticker) — result dict carries fg_score, fg_extreme_fear, fg_extreme_greed for Phase 3 use
- Google Trends runs concurrently alongside the 6 sentiment sources within each ticker's asyncio.gather — not a separate sequential pass
- Composite score deliberately NOT materialised in pipeline — Phase 3 queries raw sentiment_signals rows and computes at decision time to allow re-weighting
- _build_collectors() checks tickers_list length before any index access to prevent IndexError on empty watchlist config

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Full sentiment pipeline is functional end-to-end: session open triggers collect_all_sentiment(), which fans out across all 8 sources and writes to sentiment_signals, trends_signals, and macro_sentiment tables
- Phase 3 (Logic Engine) can query sentiment_signals to compute composite scores at decision time
- Collectors with missing API keys degrade gracefully — system works with partial credentials

---
*Phase: 02-sentiment-pipeline*
*Completed: 2026-04-22*
