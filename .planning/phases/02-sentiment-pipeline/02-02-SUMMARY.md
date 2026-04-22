---
phase: 02-sentiment-pipeline
plan: "02"
subsystem: sentiment
tags: [alpaca-py, finnhub-python, finbert, asyncio, news, social-sentiment]

# Dependency graph
requires:
  - phase: 02-01
    provides: SentimentCollector Protocol, score_text() FinBERT function, Settings with API keys

provides:
  - AlpacaNewsCollector: fetches last-24h Benzinga news via alpaca-py, scores with FinBERT
  - FinnhubNewsCollector: fetches last-24h company news via finnhub-python, scores with FinBERT
  - FinnhubSocialCollector: fetches pre-computed social sentiment, converts bullishPercent to [-1,1]
  - collectors/__init__.py: clean package export of all three collectors

affects: [02-03, 02-04, 02-05, pipeline orchestration]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "asyncio.to_thread() wraps all blocking SDK calls — keeps async event loop non-blocking"
    - "None return (not (0.0, '')) signals no-content vs genuinely neutral — pipeline excludes None sources"
    - "FinnhubAPIException 403 caught explicitly — free-tier restriction treated as absent source, not error"
    - "combined[:1500] pre-truncates FinBERT input; raw_text = combined[:500] stored in DB"

key-files:
  created:
    - src/apex/sentiment/collectors/alpaca_news.py
    - src/apex/sentiment/collectors/finnhub_news.py
    - src/apex/sentiment/collectors/finnhub_social.py
  modified:
    - src/apex/sentiment/collectors/__init__.py

key-decisions:
  - "FinnhubSocialCollector catches FinnhubAPIException (not generic Exception) first — ensures 403 is logged as warning not error, preserving correct severity in monitoring"
  - "Social sentiment uses bullishPercent from Reddit sub-score (not overall) — Reddit is the primary signal source in Finnhub's data"
  - "No FinBERT in FinnhubSocialCollector — endpoint provides pre-scored data; raw_text is a description, not model input"

patterns-established:
  - "Collector init accepts Settings; API client constructed in __init__ — no lazy init to surface config errors early"
  - "All three collectors run SDK calls via asyncio.to_thread() — consistent non-blocking pattern for sync SDKs"

requirements-completed: [SENT-01]

# Metrics
duration: 2min
completed: 2026-04-22
---

# Phase 2 Plan 02: News Collectors Summary

**Three FinBERT-scored news collectors (Alpaca Benzinga, Finnhub company news, Finnhub social) using asyncio.to_thread() for non-blocking SDK calls, with graceful 403 degradation for paid-tier Finnhub endpoints**

## Performance

- **Duration:** 2 min
- **Started:** 2026-04-22T09:36:55Z
- **Completed:** 2026-04-22T09:38:30Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments

- AlpacaNewsCollector: fetches last-24h Benzinga news via alpaca-py NewsClient, concatenates headline+summary, scores with FinBERT, returns (score, combined[:500]) | None
- FinnhubNewsCollector: fetches last-24h company news via finnhub-python, scores with FinBERT, returns (score, combined[:500]) | None
- FinnhubSocialCollector: converts pre-computed bullishPercent (0-100) to [-1,1], catches 403 gracefully — returns None when paid-tier endpoint unavailable
- All three satisfy SentimentCollector Protocol; collectors package exports all three cleanly

## Task Commits

Each task was committed atomically:

1. **Task 1: AlpacaNewsCollector and FinnhubNewsCollector** - `cb2680e` (feat)
2. **Task 2: FinnhubSocialCollector and __init__.py exports** - `a539a3a` (feat)

## Files Created/Modified

- `src/apex/sentiment/collectors/alpaca_news.py` - AlpacaNewsCollector implementing SentimentCollector via alpaca-py
- `src/apex/sentiment/collectors/finnhub_news.py` - FinnhubNewsCollector implementing SentimentCollector via finnhub-python
- `src/apex/sentiment/collectors/finnhub_social.py` - FinnhubSocialCollector with 403-safe pre-scored social sentiment
- `src/apex/sentiment/collectors/__init__.py` - Package exports for all three collectors

## Decisions Made

- FinnhubSocialCollector catches `FinnhubAPIException` before generic `Exception` so 403 logs as `warning` (not `error`) — correct severity for a known restriction, not a failure
- Social score uses Reddit's `bullishPercent` sub-score (not the overall endpoint aggregate) — Reddit provides the most data-rich sub-score in Finnhub's response structure
- No FinBERT call in FinnhubSocialCollector — Finnhub provides pre-computed sentiment; raw_text is a human-readable description of the score, not model input text

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required. API keys already covered in Plan 01 Settings extension.

## Next Phase Readiness

- All three news/social collectors ready for use in pipeline orchestration
- Plan 02-03 can proceed: StockTwits and Reddit collectors (similar asyncio.to_thread pattern)
- No blockers

---
*Phase: 02-sentiment-pipeline*
*Completed: 2026-04-22*
