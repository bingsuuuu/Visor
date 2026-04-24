---
phase: 03-logic-engine
plan: "01"
subsystem: models
tags: [regime-classification, statsmodels, numpy, ljung-box, atr, vix, dataclass, duckdb, mlflow]

requires:
  - phase: 01-data-infrastructure
    provides: ApexRepository, signal_log schema, Settings dataclass
  - phase: 02-sentiment-pipeline
    provides: sentiment collection pipeline wired into run_session()

provides:
  - RegimeClassifier with 5 regime constants and classify() method (VIX/ATR/Ljung-Box priority stack)
  - compute_atr() static method on RegimeClassifier
  - StrategySignal dataclass matching signal_log schema
  - ApexRepository.update_signal_confirmed(), update_signal_expired(), get_signal_confirmed()
  - Settings.mlflow_tracking_uri field (absolute path, CWD-independent)

affects: [03-02, 03-03, 03-04, 03-05, 04-intelligence-layer, 05-safety-layer]

tech-stack:
  added: [statsmodels.stats.diagnostic.acorr_ljungbox, numpy.percentile]
  patterns:
    - "Priority-ordered if-chain in classify() — each condition short-circuits remaining checks"
    - "Ljung-Box applied to RETURNS (pct_change), not price levels — stationary input for valid test"
    - "update_signal_expired() guards with IS NULL to prevent expiry/confirm race condition"
    - "TDD cycle: RED commit then GREEN commit for each new module"

key-files:
  created:
    - src/apex/models/regime.py
    - src/apex/strategies/base.py
    - tests/models/__init__.py
    - tests/models/test_regime.py
  modified:
    - src/apex/models/__init__.py
    - src/apex/strategies/__init__.py
    - src/apex/data/repository.py
    - src/apex/config.py

key-decisions:
  - "Ljung-Box run on 30d daily RETURNS (pct_change), not raw price levels — prices are non-stationary and always show spurious autocorrelation"
  - "80th percentile threshold computed from the full atr_series passed in — caller controls window size (252d recommended)"
  - "update_signal_expired() has WHERE operator_confirmed IS NULL guard — prevents TOCTOU race if operator confirms while expiry task runs"
  - "mlflow_tracking_uri resolves using Path(__file__) — absolute path from source tree, immune to CWD differences between CLI and scheduler invocations"
  - "StrategySignal.to_signal_log_record() always includes veto_decision and operator_confirmed even when None — DuckDB stores SQL NULL for pending signals"
  - "da_penalty field is 0.0 stub in Phase 3; real DA scoring deferred to Phase 5"

patterns-established:
  - "RegimeClassifier priority stack: Macro-Shock > High-Vol > Trending > Range-Bound"
  - "StrategySignal is the single shared type across all strategies and the signal queue"
  - "Repository mutation methods are fine-grained (per-field updates, not full upsert) for Telegram callbacks and async expiry"

requirements-completed: [REG-01, REG-02]

duration: 3min
completed: 2026-04-24
---

# Phase 3 Plan 01: Type Contracts and Regime Classification Summary

**Five-regime VIX/ATR/Ljung-Box classifier, StrategySignal dataclass, signal-state repo mutations, and mlflow URI setting — all Phase 3 shared contracts in place**

## Performance

- **Duration:** 3 min
- **Started:** 2026-04-24T00:49:38Z
- **Completed:** 2026-04-24T00:52:19Z
- **Tasks:** 2
- **Files modified:** 8

## Accomplishments

- RegimeClassifier with 5 regime constants, Ljung-Box trend detection on returns, ATR 80th-percentile threshold — full priority stack covered by 11 tests
- StrategySignal dataclass with all signal_log schema fields, to_signal_log_record() handling nullable booleans correctly
- Three signal-state mutation methods on ApexRepository (update_signal_confirmed, update_signal_expired, get_signal_confirmed) with race-condition guard
- Settings.mlflow_tracking_uri added as absolute path computed from source tree root

## Task Commits

Each task was committed atomically:

1. **Test(03-01): add failing tests for RegimeClassifier** - `13c7619` (test — RED phase)
2. **Feat(03-01): implement RegimeClassifier with 5-regime VIX/ATR/Ljung-Box logic** - `8d37e8d` (feat — GREEN phase)
3. **Feat(03-01): add StrategySignal dataclass, signal-state repo methods, mlflow URI** - `8f77425` (feat)

## Files Created/Modified

- `src/apex/models/regime.py` - RegimeClassifier class with MACRO_SHOCK/HIGH_VOL/TRENDING_BULLISH/TRENDING_BEARISH/RANGE_BOUND constants, classify(), compute_atr()
- `src/apex/models/__init__.py` - Exports RegimeClassifier
- `src/apex/strategies/base.py` - StrategySignal dataclass matching signal_log schema
- `src/apex/strategies/__init__.py` - Exports StrategySignal
- `src/apex/data/repository.py` - Added update_signal_confirmed(), update_signal_expired(), get_signal_confirmed()
- `src/apex/config.py` - Added mlflow_tracking_uri field to Settings
- `tests/models/__init__.py` - New test package init
- `tests/models/test_regime.py` - 11 tests covering all 5 regime states, priority override, ATR boundary, compute_atr

## Decisions Made

- Ljung-Box applied to 30d daily returns (pct_change), not raw prices — raw prices are non-stationary and would always show spurious autocorrelation, producing false Trending signals
- update_signal_expired() WHERE guard prevents expiry firing after operator confirmation in the TOCTOU window
- mlflow_tracking_uri uses Path(__file__) to produce an absolute path — prevents MLflow run-logging failures when the process CWD differs from the project root
- StrategySignal.to_signal_log_record() always emits veto_decision and operator_confirmed (even as None) so the upsert correctly writes SQL NULL for pending signals rather than omitting columns

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None — statsmodels RuntimeWarning on flat price series (zero-variance returns → undefined ACF) is expected and benign; the range-bound fallback is still correctly returned.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plans 02-05 can import RegimeClassifier constants, StrategySignal, and repository methods
- RegimeClassifier.classify() is the entry point for all strategy regime-gating logic
- StrategySignal.to_signal_log_record() is ready for upsert_signal_log() in the signal queue
- No blockers for Phase 3 Plans 02-05

---
*Phase: 03-logic-engine*
*Completed: 2026-04-24*
