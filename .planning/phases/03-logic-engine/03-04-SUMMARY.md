---
phase: 03-logic-engine
plan: "04"
subsystem: strategies
tags: [orb, break-and-retest, sentiment-driven-momentum, tdd, volume-profile, sentiment-consensus, hard-kill]

requires:
  - phase: 03-logic-engine
    plan: "01"
    provides: StrategySignal dataclass, RegimeClassifier constants
  - phase: 03-logic-engine
    plan: "02"
    provides: EnsembleModel.predict() directional prediction

provides:
  - OpeningRangeBreakout.evaluate() — regime gate (Trending only), 1.5x volume gate, long/short breakout signal
  - BreakAndRetest.evaluate() — 10-bucket volume profile key level, 0.5% proximity gate, direction alignment
  - SentimentDrivenMomentum.evaluate() — full/degraded/insufficient sentiment gates, da_penalty logic
  - SentimentDrivenMomentum.get_hard_kill_dt() — T+108 hard-kill scheduling
  - strategies/__init__.py exports all three classes

affects: [03-05, 04-intelligence-layer, 05-safety-layer]

dependency-graph:
  requires: [03-01, 03-02]
  provides: [OpeningRangeBreakout, BreakAndRetest, SentimentDrivenMomentum]
  affects: [03-05]

tech-stack:
  added: []
  patterns:
    - "Regime gate as first check — short-circuits all further computation on blocked regimes"
    - "ORB volume gate skips (not blocks) when avg_5min_volume_20d=None — graceful degradation for missing intraday data"
    - "B&R key level derived from 10-bucket OHLCV volume histogram — highest-volume bucket midpoint is the supply/demand zone"
    - "SDM validity rules: absent key = invalid, explicit None = invalid, 0.0 = valid neutral (no directional vote)"
    - "SDM gate tiers: 5 valid → 4-of-5 consensus required; 3-4 valid → majority wins + da_penalty=0.10; <3 → suppressed"
    - "SAFE-03 position sizing formula: account_equity * 0.01 / abs(entry - stop) — stub in Phase 3, enforced in Phase 5"
    - "TDD cycle: RED commit (273514d) then GREEN commit (1f47eee)"

key-files:
  created:
    - src/apex/strategies/orb.py
    - src/apex/strategies/breakretest.py
    - src/apex/strategies/sdm.py
    - tests/strategies/__init__.py
    - tests/strategies/test_orb.py
    - tests/strategies/test_breakretest.py
    - tests/strategies/test_sdm.py
  modified:
    - src/apex/strategies/__init__.py

key-decisions:
  - "ORB volume gate bypassed (not blocked) when avg_5min_volume_20d=None — Research Pitfall 6 acknowledged; logs warning; prevents strategy blackout when intraday 5-min bars are unavailable in Phase 3"
  - "B&R direction alignment enforced per regime: Trending-Bullish accepts only long (positive prediction); Trending-Bearish accepts only short; High-Volatility accepts both — aligns with regime semantics"
  - "SDM None vs 0.0 distinction: absent/None source = invalid (not counted toward valid total); 0.0 score = valid neutral (counted as valid, no bullish/bearish vote) — prevents neutral data masquerading as a real consensus"
  - "SDM degraded gate fires on 3-4 valid sources with majority direction — adds da_penalty=0.10 to signal rather than suppressing; ensures Phase 5 DA scoring can penalise lower-confidence signals appropriately"
  - "B&R 10-bucket histogram uses OHLCV midpoint (avg of high+low) per candle for bucket attribution — more representative than close price alone"

metrics:
  duration: 205s
  started: "2026-04-24T01:18:22Z"
  completed: "2026-04-24T01:21:47Z"
  tasks: 2
  files_modified: 8

requirements-completed: [STR-01, STR-02, STR-03]
---

# Phase 3 Plan 04: ORB, Break-and-Retest, and SDM Strategies Summary

**Three self-contained strategy evaluators returning StrategySignal: ORB with 1.5x volume gate, B&R with 10-bucket volume-profile key level, and SDM with full/degraded/insufficient sentiment consensus tiers and T+108 hard-kill — 27 TDD tests GREEN**

## Performance

- **Duration:** ~205 seconds (3.4 min)
- **Started:** 2026-04-24T01:18:22Z
- **Completed:** 2026-04-24T01:21:47Z
- **Tasks:** 2 (RED + GREEN TDD cycle)
- **Files modified:** 8

## Accomplishments

- `OpeningRangeBreakout.evaluate()`: Regime gate (Trending-Bullish/Bearish only), 1.5x first-5-min volume gate with graceful bypass when intraday data is None, long breakout (close > high + prediction > 0) and short breakout (close < low + prediction < 0) detection, SAFE-03 position sizing
- `BreakAndRetest.evaluate()`: Regime gate (blocked in Range-Bound/Macro-Shock), 10-bucket volume histogram over 20-day OHLCV to identify highest-volume key level, 0.5% proximity check, direction alignment enforced per regime type, 1% stop with 2R target
- `SentimentDrivenMomentum.evaluate()`: Five-source sentiment gate with three tiers (full 4-of-5, degraded 3-4, suppressed <3), explicit None vs 0.0 validity distinction, da_penalty=0.10 on degraded tier
- `SentimentDrivenMomentum.get_hard_kill_dt()`: Returns signal_ts + 108 minutes exactly for T+108 signal queue scheduling
- `strategies/__init__.py` updated to export all three classes
- 27 TDD tests: 8 ORB + 7 B&R + 12 SDM — all RED first, all GREEN after implementation

## Task Commits

Each task was committed atomically:

1. **test(03-04): add failing tests for ORB, BreakAndRetest, SDM strategies** - `273514d` (test — RED phase)
2. **feat(03-04): implement ORB, BreakAndRetest, SDM strategies (GREEN phase)** - `1f47eee` (feat — GREEN phase)

## Files Created/Modified

- `src/apex/strategies/orb.py` — OpeningRangeBreakout with regime/volume gates, long/short direction, SAFE-03 sizing
- `src/apex/strategies/breakretest.py` — BreakAndRetest with volume profile key level, proximity/direction alignment, 2R target
- `src/apex/strategies/sdm.py` — SentimentDrivenMomentum with tiered sentiment gate, None/0.0 validity, da_penalty, get_hard_kill_dt()
- `src/apex/strategies/__init__.py` — Exports StrategySignal + all three new classes
- `tests/strategies/__init__.py` — New test package init
- `tests/strategies/test_orb.py` — 8 TDD tests
- `tests/strategies/test_breakretest.py` — 7 TDD tests
- `tests/strategies/test_sdm.py` — 12 TDD tests

## Decisions Made

- ORB volume gate bypassed (not blocked) when avg_5min_volume_20d=None — intraday 5-min bar history may not be in internal_factors yet in Phase 3; blocking the strategy entirely would be worse than logging a warning and proceeding
- B&R direction alignment per regime: Trending-Bullish only accepts long (positive prediction); Trending-Bearish only short; High-Volatility accepts both — matches the regime semantics where a bearish prediction in a bullish trend is a directional contradiction
- SDM None vs 0.0 distinction: absent key and explicit None → invalid (reduces valid count); 0.0 → valid but neutral (counted, no vote direction) — prevents accidental suppression of genuine neutral scores
- SDM degraded gate fires with da_penalty rather than suppressing: a 3-4 source majority is still meaningful signal; Phase 5 DA scoring uses the penalty to discount position size, so firing with penalty is more information-preserving than discarding

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] B&R direction alignment missing for Trending regimes**
- **Found during:** Task 2 (GREEN phase, test_br_prediction_misaligned)
- **Issue:** B&R initially fired a short signal for negative prediction even in Trending-Bullish regime — the plan specifies "prediction direction aligns" but the first implementation treated any non-zero prediction as valid regardless of regime direction
- **Fix:** Added regime-direction guards: `Trending-Bullish` only allows `is_long` (prediction > 0); `Trending-Bearish` only allows `is_short` (prediction < 0); `High-Volatility` allows both
- **Files modified:** `src/apex/strategies/breakretest.py`
- **Commit:** `1f47eee`

## Self-Check

### Files exist:
- [x] src/apex/strategies/orb.py
- [x] src/apex/strategies/breakretest.py
- [x] src/apex/strategies/sdm.py
- [x] src/apex/strategies/__init__.py (modified)
- [x] tests/strategies/__init__.py
- [x] tests/strategies/test_orb.py
- [x] tests/strategies/test_breakretest.py
- [x] tests/strategies/test_sdm.py

### Commits exist:
- [x] 273514d — test(03-04) RED phase
- [x] 1f47eee — feat(03-04) GREEN phase

### Tests pass: 27/27

## Self-Check: PASSED
