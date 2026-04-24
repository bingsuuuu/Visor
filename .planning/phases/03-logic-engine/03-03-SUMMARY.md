---
phase: 03-logic-engine
plan: "03"
subsystem: models
tags: [dtw, transfer-learning, tslearn, regime-detection, retraining-triggers, tdd]

requires:
  - phase: 03-logic-engine
    plan: "01"
    provides: ApexRepository, signal_log schema, StrategySignal, RegimeClassifier constants

provides:
  - compute_dtw_weights() standalone function with Z-scoring, budget-aware floor, and no-ZeroDivision guard
  - DTWTransfer class: compute_all_weights(), get_target_weights(), check_retraining_triggers()
  - MDL-06 partial: event-triggered DTW recomputation at session open (regime shift within 24h)
  - MDL-07: all three retraining trigger conditions (VIX>30 x3 sessions, regime shift 5+ sessions, accuracy_21d<50%)

affects: [03-04, 03-05, 04-intelligence-layer]

dependency-graph:
  requires: [03-01]
  provides: [DTWTransfer, compute_dtw_weights]
  affects: [03-04, 03-05]

tech-stack:
  added: [tslearn>=0.6.4, numba>=0.61 (transitive), llvmlite>=0.47 (transitive)]
  patterns:
    - "Z-score each close array before DTW — removes price-magnitude dominance (Research Pitfall 4)"
    - "Budget-aware floor redistribution: partition free/floored sources, assign min_weight to floored, distribute budget proportionally to free, repeat until stable"
    - "check_retraining_triggers() queries internal_factors for ^VIX history; falls back to current_vix when history absent"
    - "regime shift trigger queries signal_log DESC LIMIT 5, checks uniform single non-Range-Bound regime"
    - "TDD cycle: RED commit then GREEN commit — 8 tests total"

key-files:
  created:
    - src/apex/models/dtw_transfer.py
    - tests/models/test_dtw_transfer.py
  modified:
    - src/apex/models/__init__.py
    - requirements.txt

key-decisions:
  - "Budget-aware floor redistribution (not naive floor-then-normalise): with extreme dominant source (near-zero DTW dist), naive approach compresses other sources below floor after normalisation; budget-aware partitioning guarantees every weight >= min_weight and sum == 1.0 exactly"
  - "Z-score applied before DTW using per-series mean/std — prevents AAPL ($180) always dominating AMD ($100) purely due to price magnitude; pattern shape drives distance not price level"
  - "VIX trigger queries internal_factors for ^VIX history; if fewer than 3 rows, pads with current_vix (conservative — single high reading alone does not trigger)"
  - "MDL-06 monthly APScheduler job deferred per CONTEXT.md locked decision — event-triggered checks at every session open are sufficient for Phase 3"
  - "DTW weights held in-memory per session, NOT persisted to DuckDB — re-derived from fresh 63-day close at every session open"

metrics:
  duration: 8min
  started: "2026-04-24T01:07:44Z"
  completed: "2026-04-24T01:16:21Z"
  tasks: 2
  files_modified: 4
---

# Phase 3 Plan 03: DTW Transfer Weights + Retraining Trigger Check Summary

**Z-scored DTW weight computation with budget-aware floor and all three MDL-07 retraining triggers — 8 TDD tests GREEN**

## Performance

- **Duration:** 8 min
- **Started:** 2026-04-24T01:07:44Z
- **Completed:** 2026-04-24T01:16:21Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments

- `compute_dtw_weights()`: Z-score each 63-day close array before DTW via tslearn, budget-aware floor redistribution guaranteeing every weight >= min_weight (default 0.05) after normalisation, 1/dist weighting with `max(dist, 1e-9)` guard
- `DTWTransfer` class: `compute_all_weights(as_of)` fetches from ApexRepository and computes weights for all target tickers; `get_target_weights(ticker, as_of)` convenience wrapper; `check_retraining_triggers()` covers all three MDL-07 conditions
- MDL-06 partial coverage: DTW recomputed at every `compute_all_weights()` call (session open), covering the "regime shift within 24h" trigger; monthly APScheduler job deferred per CONTEXT.md locked decision
- MDL-07 full coverage: VIX>30 for 3 consecutive sessions (with ^VIX internal_factors query + fallback), 5-session uniform regime shift, accuracy_21d < 0.50
- tslearn>=0.6.4 added to requirements.txt; DTWTransfer and compute_dtw_weights exported from `apex.models`

## Task Commits

Each task was committed atomically:

1. **test(03-03): add failing tests for DTWTransfer** - `6ce63e3` (test — RED phase)
2. **feat(03-03): implement DTWTransfer with Z-scored DTW weights and retraining triggers** - `65a4e8b` (feat — GREEN phase)

## Files Created/Modified

- `src/apex/models/dtw_transfer.py` - DTWTransfer class, compute_dtw_weights() with budget-aware floor and Z-scoring
- `tests/models/test_dtw_transfer.py` - 8 TDD tests: sums-to-one, floor, identical series, Z-score, accuracy trigger, no-trigger, VIX trigger, regime shift trigger
- `src/apex/models/__init__.py` - Added DTWTransfer and compute_dtw_weights exports
- `requirements.txt` - Added tslearn>=0.6.4

## Decisions Made

- Budget-aware floor redistribution instead of naive floor-then-normalise: the naive approach fails when one source has near-zero DTW distance (dominates after normalisation, compressing others below the min floor). Budget partitioning assigns exactly min_weight to floored sources and redistributes the remaining budget among free sources proportionally, guaranteeing the invariant holds.
- Z-scoring is critical (Research Pitfall 4): raw price levels make high-priced sources always dominate due to magnitude alone, not pattern similarity. Z-scoring removes this bias.
- MDL-06 APScheduler deferred per CONTEXT.md locked decision — event-triggered recomputation at every session open covers the regime-shift-within-24h requirement sufficiently for Phase 3.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Naive floor-then-normalise compressed floored weights below min_weight**
- **Found during:** Task 2 (GREEN phase, test_dtw_floor_applied)
- **Issue:** After flooring raw weights to min_weight and then normalising by the sum, a dominant source (AAPL near-identical to target) caused MSFT/GOOG to be divided down to ~0.0000001, far below 0.05
- **Fix:** Replaced with budget-aware floor redistribution that partitions sources into floored/free, assigns min_weight to floored sources, distributes remaining budget (1 - n_floored * min_weight) to free sources proportionally, iterating until stable
- **Files modified:** src/apex/models/dtw_transfer.py
- **Commit:** 65a4e8b

**2. [Rule 1 - Bug] Test helper used wrong signal_log column names**
- **Found during:** Task 2 (GREEN phase, retraining trigger tests)
- **Issue:** _make_repo_with_signal_log() used signal_type, confidence, predicted_ma_diff etc. — columns that don't exist in the actual schema; actual schema has strategy_type, entry_price, stop_loss, target_price, position_size_usd, da_penalty
- **Fix:** Updated test helper to use correct column names matching schema.py
- **Files modified:** tests/models/test_dtw_transfer.py
- **Commit:** 65a4e8b

## Self-Check

### Files exist:
- [x] src/apex/models/dtw_transfer.py
- [x] tests/models/test_dtw_transfer.py
- [x] src/apex/models/__init__.py (modified)
- [x] requirements.txt (modified)

### Commits exist:
- [x] 6ce63e3 — test(03-03) RED phase
- [x] 65a4e8b — feat(03-03) GREEN phase

### Tests pass: 8/8

## Self-Check: PASSED
