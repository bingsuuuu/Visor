---
phase: 02-sentiment-pipeline
plan: "03"
subsystem: sentiment
tags: [stocktwits, reddit, asyncpraw, aiohttp, finbert, sentiment-analysis]

# Dependency graph
requires:
  - phase: 02-01
    provides: SentimentCollector Protocol, score_text() FinBERT function, Settings with reddit credentials
provides:
  - StockTwitsCollector: public API bull/bear ratio scorer (no FinBERT, pre-labeled)
  - RedditCollector: asyncpraw 4-subreddit collector with FinBERT scoring and company-name matching
affects: [02-05-pipeline-orchestration, 02-04-grok-collector]

# Tech tracking
tech-stack:
  added: [asyncpraw, aiohttp (already present)]
  patterns: [async-context-manager for external API sessions, regex ticker matching with word boundaries and $ prefix]

key-files:
  created:
    - src/apex/sentiment/collectors/stocktwits.py
    - src/apex/sentiment/collectors/reddit.py
  modified: []

key-decisions:
  - "StockTwits uses pre-labeled bull/bear counts — no FinBERT needed; score = (bull-bear)/total in [-1,1]"
  - "RedditCollector requires REDDIT credentials at __init__ time; raises ValueError if missing — fail-fast rather than silent no-op"
  - "asyncpraw Reddit session opened and closed via async with to prevent resource leaks across the 4-subreddit loop"
  - "Reddit body_snippet capped at 400 chars + title so combined finbert_input stays well under 1500-char limit"
  - "sub.new() break-on-old-post optimization: since posts are reverse-chronological, first post older than 24h means all subsequent are also old"

patterns-established:
  - "Collector: returns None (never 0.0) when no scoreable content — matches SentimentCollector Protocol contract"
  - "Ticker pattern: [$]{ticker}|word_boundary{ticker}|word_boundary{company} — covers all common mention styles"
  - "Error handling: per-subreddit try/except with continue so one failing sub doesn't abort the entire collection"

requirements-completed: [SENT-02]

# Metrics
duration: 2min
completed: 2026-04-22
---

# Phase 2 Plan 03: StockTwits and Reddit Collectors Summary

**StockTwitsCollector using public REST API bull/bear ratio and RedditCollector with asyncpraw + FinBERT scoring across 4 subreddits**

## Performance

- **Duration:** 2 min
- **Started:** 2026-04-22T18:16:52Z
- **Completed:** 2026-04-22T18:18:30Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- StockTwitsCollector: fetches 30 most recent messages from api.stocktwits.com, counts Bullish/Bearish pre-labeled entries, returns (bull-bear)/total score in [-1,1] or None if no labeled messages
- RedditCollector: collects up to 50 posts per subreddit (200 total cap) from the last 24h across r/wallstreetbets, r/stocks, r/options, r/investing; filters by $TICKER/word-boundary/company name; scores via FinBERT
- Both collectors satisfy SentimentCollector Protocol; all 49 existing tests pass

## Task Commits

Each task was committed atomically:

1. **Task 1: StockTwitsCollector (public API, no auth, no FinBERT)** - `1dd8305` (feat)
2. **Task 2: RedditCollector with asyncpraw + FinBERT** - `6e57ea1` (feat)

## Files Created/Modified

- `src/apex/sentiment/collectors/stocktwits.py` - StockTwitsCollector: public aiohttp GET, bull/bear ratio scoring, returns (score, description[:500]) | None
- `src/apex/sentiment/collectors/reddit.py` - RedditCollector: asyncpraw context manager, 4-subreddit scan, regex ticker matching, FinBERT scoring, returns (score, raw_text[:500]) | None

## Decisions Made

- StockTwits uses the pre-labeled bull/bear API fields directly — FinBERT would add latency and noise on top of data that's already annotated by humans; ratio formula keeps score in [-1,1] naturally
- RedditCollector raises ValueError at __init__ if credentials are missing — fail-fast is safer than silently returning None on every collect() call
- asyncpraw opened and closed in a single async with block wrapping all 4 subreddits — one session, minimal overhead
- body_snippet capped at 400 chars per post so title + body combined stays under 1500 chars without needing character arithmetic per-post
- break on first post older than 24h since sub.new() returns newest-first — avoids scanning stale posts

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required beyond existing REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET env vars documented in 02-01.

## Next Phase Readiness

- StockTwits and Reddit collectors ready for integration into pipeline orchestrator (02-05)
- Two of the six SENT-02 composite sources now implemented (combined with alpaca_news and finnhub_news from 02-02)
- Grok XSearch collector (02-04) already committed; pipeline orchestration is next

---
*Phase: 02-sentiment-pipeline*
*Completed: 2026-04-22*
