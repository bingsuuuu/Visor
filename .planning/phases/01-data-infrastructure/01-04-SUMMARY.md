---
phase: 01-data-infrastructure
plan: "04"
subsystem: database
tags: [alpaca, yfinance, websocket, asyncio, duckdb, ohlcv, ingest, backoff]

# Dependency graph
requires:
  - phase: 01-02
    provides: ApexRepository.upsert_ohlcv() and get_ohlcv() — the only write path to DuckDB
  - phase: 01-03
    provides: send_alert(CRITICAL) hook used by on_disconnect_alert in ReconnectingStream
provides:
  - ReconnectingStream — Alpaca WebSocket live ingest with exponential backoff and yfinance fallback
  - bulk_load_alpaca() — idempotent Alpaca historical bulk load (2020-present daily bars)
  - yfinance_backfill() — single-call batched pre-2020 gap fill (2010-2020)
  - consume_bars() — asyncio.Queue consumer that drains bar data to DuckDB
  - ingest_all_historical() — orchestrates full historical ingest in one call
affects:
  - 01-05-preprocessing
  - 01-06-backtester
  - phase-02-sentiment-pipeline

# Tech tracking
tech-stack:
  added: [alpaca-py StockHistoricalDataClient, alpaca-py StockDataStream, yfinance]
  patterns:
    - asyncio.Queue as write buffer between WebSocket callback thread and DuckDB consumer
    - Exponential backoff with capped MAX_BACKOFF before fallback activation
    - Single batched yf.download() call — never per-ticker loop
    - Backoff resets only on clean disconnect, not on connection attempt

key-files:
  created:
    - src/apex/data/ingest_historical.py
    - src/apex/data/ingest_live.py
    - tests/test_ingest_historical.py
    - tests/test_ingest_live.py
  modified: []

key-decisions:
  - "Backoff resets only after clean (non-exception) stream.run() return, not on connection attempt — ensures doubling persists through rapid reconnects"
  - "yfinance mock MultiIndex uses (ticker, metric) ordering to match real group_by='ticker' response format"
  - "consume_bars() is a separate coroutine — WebSocket callback never writes directly to DuckDB (prevents single-writer violation)"
  - "yfinance_backfill uses one batched yf.download() call for all tickers — not a per-ticker loop"

patterns-established:
  - "asyncio.Queue pattern: all DuckDB writes from async callbacks go through queue, drained by single consumer"
  - "Exponential backoff: double each disconnect, cap at MAX_BACKOFF, trigger fallback at cap"
  - "Idempotent ingest: INSERT OR IGNORE via upsert_ohlcv() handles duplicates silently"

requirements-completed: [INF-03, INF-04]

# Metrics
duration: 12min
completed: 2026-04-08
---

# Phase 1 Plan 4: Data Ingest Pipelines Summary

**Alpaca WebSocket live stream with 1s→60s exponential backoff + yfinance fallback, and idempotent historical bulk loader covering 2010-present via single batched yfinance call and Alpaca daily bars**

## Performance

- **Duration:** 12 min
- **Started:** 2026-04-08T15:16:26Z
- **Completed:** 2026-04-08T15:28:26Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments

- Historical ingest with idempotent Alpaca bulk load (2020-present) and yfinance one-time backfill (2010-2020) using a single batched download call
- Live ingest with ReconnectingStream: exponential backoff (1→2→4→8→16→32→60s capped), on_fallback triggered at MAX_BACKOFF, on_disconnect_alert hook for Telegram CRITICAL alerts
- asyncio.Queue pattern established — bar callbacks never touch DuckDB directly; single consumer coroutine drains queue

## Task Commits

Each task was committed atomically:

1. **Task 1: Historical ingest** - `cfabf4b` (feat)
2. **Task 2: Live ingest** - `653a4f6` (feat)

**Plan metadata:** _(pending docs commit)_

_Note: TDD tasks — test files written first (RED), then implementation (GREEN), combined into single commit per task_

## Files Created/Modified

- `src/apex/data/ingest_historical.py` — bulk_load_alpaca(), yfinance_backfill(), ingest_all_historical()
- `src/apex/data/ingest_live.py` — ReconnectingStream, consume_bars()
- `tests/test_ingest_historical.py` — 4 tests: idempotency, single-batch call, empty response, column normalisation
- `tests/test_ingest_live.py` — 4 tests: backoff doubling, fallback at MAX_BACKOFF, queue-to-repo write, backoff reset on clean disconnect

## Decisions Made

- Backoff resets only after `stream.run()` returns cleanly (no exception) — not at connection attempt start. This ensures rapid reconnects correctly grow the backoff rather than resetting it each cycle.
- yfinance mock in tests uses `(ticker, metric)` MultiIndex ordering to match the real `group_by="ticker"` response structure. The plan's provided mock helper had `(metric, ticker)` ordering which would fail silently.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Backoff reset placement caused infinite non-growing backoff**
- **Found during:** Task 2 (ReconnectingStream implementation)
- **Issue:** Plan placed `self._backoff = INITIAL_BACKOFF` before `stream.run()` in the try block. Since mock `run()` raises immediately, every connect attempt reset backoff to 1.0 — backoff never grew, fallback never triggered, test hung infinitely.
- **Fix:** Moved backoff reset to AFTER `stream.run()` returns without exception (clean disconnect path). Exception path no longer resets backoff.
- **Files modified:** src/apex/data/ingest_live.py
- **Verification:** test_backoff_doubles_on_disconnect shows sleep calls doubling [1.0, 2.0, 4.0, 8.0, 16.0, 32.0]; fallback triggers at MAX_BACKOFF
- **Committed in:** 653a4f6 (Task 2 commit)

**2. [Rule 1 - Bug] Test mock MultiIndex (metric, ticker) ordering did not match real yfinance (ticker, metric) format**
- **Found during:** Task 1 (yfinance_backfill test GREEN phase)
- **Issue:** `_make_yfinance_df` helper in tests built MultiIndex with `(metric, ticker)` ordering (e.g., top level = "Open", "High", ...). Real yfinance `group_by="ticker"` produces `(ticker, metric)` ordering (top level = "AAPL", "MSFT", ...). Accessing `raw[ticker]` with metric-first ordering raises KeyError, silently returning 0 rows.
- **Fix:** Rewrote `_make_yfinance_df` to build `(ticker, metric)` MultiIndex matching real yfinance output.
- **Files modified:** tests/test_ingest_historical.py
- **Verification:** test_yfinance_backfill_is_idempotent now passes with rows1==10, rows2==0
- **Committed in:** cfabf4b (Task 1 commit)

---

**Total deviations:** 2 auto-fixed (2 Rule 1 bugs)
**Impact on plan:** Both fixes were necessary for correctness. The backoff fix is behaviorally important for production — without it, the live stream would never activate the yfinance fallback. No scope creep.

## Issues Encountered

- First test run for live ingest hung indefinitely due to backoff reset bug described above. Diagnosed by running the backoff loop in isolation to observe backoff values staying at 2.0 rather than growing.

## User Setup Required

None - no external service configuration required for these modules. Live API keys are passed as constructor arguments at runtime.

## Next Phase Readiness

- Both ingest entry points are production-ready and tested without live API keys
- Historical data seeding is idempotent — safe to re-run during development
- asyncio.Queue consumer pattern is established for all future async write operations
- Phase 5 (preprocessing) and Phase 6 (backtester) can consume get_ohlcv() data immediately

## Self-Check: PASSED

- src/apex/data/ingest_historical.py: FOUND
- src/apex/data/ingest_live.py: FOUND
- tests/test_ingest_historical.py: FOUND
- tests/test_ingest_live.py: FOUND
- .planning/phases/01-data-infrastructure/01-04-SUMMARY.md: FOUND
- Commit cfabf4b (Task 1): FOUND
- Commit 653a4f6 (Task 2): FOUND

---
*Phase: 01-data-infrastructure*
*Completed: 2026-04-08*
