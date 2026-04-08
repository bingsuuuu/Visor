---
phase: 01-data-infrastructure
plan: "06"
subsystem: backtest
tags: [walk-forward, backtesting, pdt-counter, session-runner, structlog, numpy]

# Dependency graph
requires:
  - phase: 01-data-infrastructure/01-02
    provides: ApexRepository with get_pdt_count()
  - phase: 01-data-infrastructure/01-03
    provides: Telegram alerting (build_bot, send_alert, halt_event)
  - phase: 01-data-infrastructure/01-04
    provides: Historical ingest (ingest_all_historical)
  - phase: 01-data-infrastructure/01-05
    provides: Preprocessing (fit_scaler, transform_features)
provides:
  - walk_forward_windows() — fixed 252-day rolling walk-forward with 4-period minimum enforcement
  - run_backtest() — per-window strategy execution harness
  - aggregate_results() — commission-adjusted aggregate metrics (Sharpe, mean return, total return)
  - get_pdt_count() — rolling 5-day day-trade counter delegating to repository
  - main.py — operational session entrypoint with --dry-run and --ingest-only flags
affects: [phase-02-sentiment, phase-03-logic-engine, phase-04-intelligence]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - Fixed-window walk-forward backtest (not sklearn TimeSeriesSplit expanding window)
    - Dry-run pattern: imports and config validated with no DB writes or API calls
    - Commission-adjusted aggregation: COMMISSION constant subtracted per period before Sharpe calculation

key-files:
  created:
    - src/apex/backtest.py
    - src/apex/data/pdt_counter.py
    - src/apex/main.py
    - tests/test_backtest.py
    - tests/test_pdt_counter.py
  modified:
    - Makefile

key-decisions:
  - "Fixed 252-day rolling window enforced in walk_forward_windows — not expanding; sklearn TimeSeriesSplit explicitly avoided per INF-08 research"
  - "Minimum 4 walk-forward periods enforced via AssertionError — insufficient data fails loudly"
  - "--dry-run validates config and imports only; never instantiates ApexRepository or calls network"
  - "PYTHONPATH=src added to Makefile targets — pip install -e . fails on Python 3.14 with setuptools.backends.legacy"

patterns-established:
  - "Dry-run pattern: flags bypass all I/O paths — config load only, structured JSON confirmation to stdout"
  - "Commission as constant: COMMISSION exported from backtest.py, tests import it directly for assertion"

requirements-completed: [INF-08, INF-10]

# Metrics
duration: 6min
completed: 2026-04-08
---

# Phase 1 Plan 06: Backtest Harness, PDT Counter, and Session Entrypoint Summary

**Fixed-window walk-forward backtester (252-day train / 63-day test), PDT rolling counter, and main.py session runner with --dry-run support completing the Phase 1 data infrastructure integration**

## Performance

- **Duration:** 6 min
- **Started:** 2026-04-08T15:31:40Z
- **Completed:** 2026-04-08T15:37:31Z
- **Tasks:** 2 (TDD + auto)
- **Files modified:** 6

## Accomplishments
- Walk-forward backtesting harness with fixed 252-day rolling windows, 0.025% commission per period, minimum 4 periods enforced
- PDT counter (INF-10): thin wrapper over `repo.get_pdt_count()` for display-only rolling 5-day count
- Session entrypoint (main.py): `--dry-run` exits 0 with JSON log, no DB files created, all 9 tickers visible
- Full Phase 1 test suite: 44 tests pass

## Task Commits

Each task was committed atomically:

1. **TDD RED: Failing tests** - `69caeb2` (test)
2. **Task 1: Walk-forward backtesting harness and PDT counter** - `f71785d` (feat)
3. **Task 2: Session entrypoint main.py** - `568febf` (feat)

_TDD task had separate RED and GREEN commits per protocol._

## Files Created/Modified
- `src/apex/backtest.py` - walk_forward_windows, run_backtest, aggregate_results, COMMISSION constant
- `src/apex/data/pdt_counter.py` - get_pdt_count() delegating to ApexRepository
- `src/apex/main.py` - session entrypoint with --dry-run, --ingest-only, full Phase 1 wiring
- `tests/test_backtest.py` - 7 tests covering window sizing, non-expanding windows, commission, assertion
- `tests/test_pdt_counter.py` - 2 tests covering return type and delegation
- `Makefile` - PYTHONPATH=src added to all python -m targets (deviation fix)

## Decisions Made
- Fixed 252-day window enforced (not expanding): sklearn TimeSeriesSplit produces expanding windows which violates INF-08 fixed-window requirement
- Minimum 4 periods enforced via AssertionError: fails loudly rather than silently producing unusable results
- COMMISSION exported as constant from backtest.py so tests can import it directly for assertion without hardcoding the value

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Makefile missing PYTHONPATH — python -m apex.main fails without it**
- **Found during:** Task 2 (session entrypoint verification)
- **Issue:** `python -m apex.main --dry-run` raised `ModuleNotFoundError: No module named 'apex'` because `src/` is not on PYTHONPATH by default. `pip install -e .` fails on Python 3.14 (setuptools.backends.legacy not importable). pytest works because pyproject.toml sets `pythonpath = ["src"]` for test runs only.
- **Fix:** Added `PYTHONPATH := src` variable to Makefile; all `python -m apex.*` invocations prefixed with `PYTHONPATH=$(PYTHONPATH)`
- **Files modified:** Makefile
- **Verification:** `PYTHONPATH=src python -m apex.main --dry-run` exits 0 with dry_run_complete log
- **Committed in:** 568febf (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 blocking)
**Impact on plan:** Required for `make start` to work at all. No scope creep.

## Issues Encountered
- `pip install -e .` fails on Python 3.14 because `setuptools.backends.legacy` is not importable in newer setuptools. Resolved via PYTHONPATH approach which is compatible with the existing pytest `pythonpath = ["src"]` pattern.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Phase 1 data infrastructure complete: config, schema, repository, alerting, ingest, preprocessing, backtest, session runner all wired
- `python -m apex.main --dry-run` is the verified Phase 1 smoke test command (requires PYTHONPATH=src or `make start`)
- Phase 2 (sentiment pipeline) can import from any Phase 1 module via the established src-layout pattern

---
*Phase: 01-data-infrastructure*
*Completed: 2026-04-08*
