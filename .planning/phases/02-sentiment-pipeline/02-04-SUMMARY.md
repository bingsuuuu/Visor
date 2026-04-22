---
phase: 02-sentiment-pipeline
plan: "04"
subsystem: sentiment
tags: [grok, xai-sdk, x_search, google-trends, pytrends, fear-greed, alternative.me, aiohttp, asyncio]

# Dependency graph
requires:
  - phase: 02-sentiment-pipeline
    provides: SentimentCollector Protocol, Settings with grok_api_key, base infrastructure
provides:
  - GrokXSearchCollector with $0.05/day cost cap (keyed by UTC date) writing to sentiment_signals
  - GoogleTrendsCollector writing 7-day delta to trends_signals (not sentiment_signals)
  - FearGreedCollector writing raw 0-100 score to macro_sentiment (session gate, not composite)
affects: [02-05-pipeline-orchestrator, 05-safety-layer]

# Tech tracking
tech-stack:
  added: [xai-sdk (x_search tool), pytrends-modern (TrendReq), aiohttp (FearGreed HTTP)]
  patterns:
    - asyncio.to_thread() for all synchronous SDKs (xai-sdk, pytrends)
    - Module-level dict keyed by UTC date string for cross-midnight cost accumulation
    - round(val, 6) in accumulator to prevent floating-point drift at boundary
    - Collectors outside SentimentCollector Protocol use distinct method names (collect_delta, collect_score)

key-files:
  created:
    - src/apex/sentiment/collectors/grok_xsearch.py
    - src/apex/sentiment/collectors/google_trends.py
    - src/apex/sentiment/collectors/fear_greed.py
  modified: []

key-decisions:
  - "round(val, 6) in _add_spend prevents floating-point drift: 10 * 0.005 = 0.049999... without rounding, allowing an 11th call"
  - "GoogleTrendsCollector and FearGreedCollector intentionally do NOT implement SentimentCollector Protocol — they write to different tables and have different call patterns"
  - "FearGreedCollector.collect_score() is called once per session; GoogleTrendsCollector.collect_delta() is per-ticker — pipeline orchestrator handles routing separately"

patterns-established:
  - "Non-composite collectors use distinct method names (collect_delta, collect_score) to prevent accidental Protocol satisfaction"
  - "All blocking SDK calls wrapped in asyncio.to_thread() — never await a synchronous call directly"
  - "Cost accumulators keyed by date string not process lifetime — allows long-running process to auto-reset at midnight"

requirements-completed: [SENT-03, SENT-04, SENT-05]

# Metrics
duration: 3min
completed: 2026-04-22
---

# Phase 2 Plan 04: Auxiliary Collectors (Grok, Google Trends, Fear & Greed) Summary

**Three auxiliary sentiment collectors: Grok x_search with $0.05/day cap, Google Trends 7-day delta, and Fear & Greed Index gate — completing the eight-source collection layer**

## Performance

- **Duration:** ~3 min
- **Started:** 2026-04-22T09:36:50Z
- **Completed:** 2026-04-22T09:39:24Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments
- GrokXSearchCollector: xai-sdk x_search wrapped in asyncio.to_thread(), $0.05/day cap keyed by UTC date string, floating-point safe accumulator, satisfies SentimentCollector Protocol
- GoogleTrendsCollector: pytrends-modern TrendReq with retries/backoff, 7-day delta computation (last - first), writes to trends_signals via pipeline orchestrator
- FearGreedCollector: aiohttp GET to alternative.me/fng/, is_extreme_fear()/is_extreme_greed() helpers, GREED_DA_PENALTY=0.05, writes to macro_sentiment
- All 49 Phase 1 tests continue to pass

## Task Commits

Each task was committed atomically:

1. **Task 1: GrokXSearchCollector with daily cost cap** - `4285b55` (feat)
2. **Task 2: GoogleTrendsCollector and FearGreedCollector** - `6b2aff2` (feat)

**Plan metadata:** (docs commit — see below)

## Files Created/Modified
- `src/apex/sentiment/collectors/grok_xsearch.py` - GrokXSearchCollector with $0.05/day UTC-date-keyed cap
- `src/apex/sentiment/collectors/google_trends.py` - GoogleTrendsCollector (7-day delta, trends_signals)
- `src/apex/sentiment/collectors/fear_greed.py` - FearGreedCollector (0-100 score, macro_sentiment, gate helpers)

## Decisions Made
- round(val, 6) in _add_spend: Without rounding, Python float arithmetic makes 10 * 0.005 = 0.049999999999999996 which is less than 0.05 — the 10th call would not trigger the cap, allowing an 11th unauthorized call.
- Non-Protocol collectors named with distinct methods (collect_delta, collect_score not collect) to prevent accidental Protocol satisfaction and clearly signal different call patterns.
- FearGreedCollector and GoogleTrendsCollector intentionally excluded from SentimentCollector Protocol since they write to separate tables and have session-level vs ticker-level call semantics.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed floating-point accumulator drift in GrokXSearchCollector**
- **Found during:** Task 1 (GrokXSearchCollector cost cap verification)
- **Issue:** 10 * 0.005 evaluates to 0.049999999999999996 in Python float, which is < 0.05 — the $0.05 daily cap would not trigger after 10 calls as intended, allowing an 11th unauthorized call
- **Fix:** Applied round(val, 6) in _add_spend() so accumulated value is exactly 0.05 after 10 calls
- **Files modified:** src/apex/sentiment/collectors/grok_xsearch.py
- **Verification:** After 10 _add_spend(0.005) calls, _get_today_spend() == 0.05 and >= GROK_DAILY_CAP is True
- **Committed in:** 4285b55 (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - floating-point boundary bug)
**Impact on plan:** Essential correctness fix. Without it, Grok could make 11 calls per day, violating the $0.05 hard cap and potentially incurring unexpected API costs.

## Issues Encountered
- Floating-point precision: Python's float arithmetic makes 10 * 0.005 evaluate to slightly less than 0.05, requiring round() in the accumulator. Caught during automated verification.

## User Setup Required
None - no external service configuration required at this stage. GROK_API_KEY already in .env per Phase 2 Plan 01.

## Next Phase Readiness
- All three auxiliary collectors complete. Eight-source collection layer ready.
- Plan 05 (pipeline orchestrator) can now wire all collectors: 6 SentimentCollector sources via asyncio.gather, GoogleTrendsCollector.collect_delta() separately, FearGreedCollector.collect_score() once per session.
- FearGreedCollector gate logic (suppress bullish on extreme fear, +0.05 DA penalty on extreme greed) is implemented in collectors but gate application belongs in Phase 5 (Safety Layer).

---
*Phase: 02-sentiment-pipeline*
*Completed: 2026-04-22*
