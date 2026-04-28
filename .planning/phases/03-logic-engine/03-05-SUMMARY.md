---
phase: 03-logic-engine
plan: "05"
subsystem: infra
tags: [telegram, signal-queue, alerting, asyncio, dtw, regime, orb, mlflow, python-telegram-bot]

# Dependency graph
requires:
  - phase: 03-04
    provides: ORB, BreakAndRetest, SDM strategy classes with evaluate() interfaces
  - phase: 03-03
    provides: DTWTransfer.compute_all_weights() returning per-ticker source weight dicts
  - phase: 03-02
    provides: EnsembleModel, MLflowManager with load_production_model()
  - phase: 03-01
    provides: RegimeClassifier, StrategySignal dataclass, repository signal-state methods
provides:
  - signal_queue.py — stage_signals(), send_signal_cards(), _expire_signal() Mode 1 confirmation flow
  - alerting.py — build_bot() extended with CallbackQueryHandler for confirm/reject
  - main.py — run_session() fully wired with REG-02 gate, DTW scalar, ORB dispatch, composite sentiment injection; --train flag
affects: [04-intelligence-layer, 05-safety-layer]

# Tech tracking
tech-stack:
  added: [python-telegram-bot InlineKeyboardButton/InlineKeyboardMarkup, CallbackQueryHandler]
  patterns:
    - asyncio.create_task for fire-and-forget expiry timers
    - CallbackQueryHandler registered before build_bot() returns (not after bot_app.start())
    - DTW scalar applied uniformly in both pre-market loop and ORB intraday task
    - Composite sentiment as a feature column injected at inference time, not persisted

key-files:
  created:
    - src/apex/infra/signal_queue.py
    - tests/infra/test_signal_queue.py
  modified:
    - src/apex/infra/alerting.py
    - src/apex/main.py
    - src/apex/data/repository.py

key-decisions:
  - "CallbackQueryHandler registered inside build_bot() before return — not after bot_app.start() — consistent with PTB v22 handler lifecycle"
  - "DTW scalar = mean(dtw_weights[ticker].values()) applied to raw ensemble prediction before strategy evaluation; default 1.0 when no DTW data available"
  - "Composite sentiment score (mean of available source scores) injected as features_df['composite_sentiment'] column at inference time, not materialised in DB"
  - "_expire_signal checks get_signal_confirmed() before calling update_signal_expired() — prevents TOCTOU race with Telegram confirm callback"
  - "Training aborts gracefully with 'no feature data' when external_factors is empty — expected in Phase 3; Phase 4 data pipeline will populate it"

patterns-established:
  - "Signal expiry lifecycle: asyncio.create_task(_expire_signal()) dispatched per signal card on send; checks confirmed state before writing expired"
  - "Uniform DTW scalar application: same mean(dtw_weights[ticker].values()) computation in pre-market loop and _orb_intraday_task"
  - "REG-02 Macro-Shock gate as top-level branch in run_session() else block: suppresses all strategy evaluation and signal staging, sends WARNING alert"

requirements-completed: [REG-02, OPS-01, OPS-02, OPS-03, STR-01]

# Metrics
duration: multi-session (checkpoint at Task 3)
completed: 2026-04-27
---

# Phase 03 Plan 05: Signal Queue, Alerting, and Main.py Phase 3 Integration Summary

**Mode 1 Telegram confirmation flow wired end-to-end: signal staging with T+30 expiry lifecycle, inline Confirm/Reject callbacks, REG-02 Macro-Shock suppression gate, DTW weight scalar applied per-ticker, ORB asyncio intraday dispatch, and composite sentiment feature injection completing Phase 3 logic engine**

## Performance

- **Duration:** Multi-session (TDD Task 1 + Task 2 + checkpoint verification)
- **Started:** 2026-04-24
- **Completed:** 2026-04-27
- **Tasks:** 3 (Tasks 1 and 2 auto, Task 3 human-verify checkpoint — approved)
- **Files modified:** 5

## Accomplishments

- signal_queue.py built with stage_signals() (sorts by da_penalty ascending), send_signal_cards() (Telegram inline keyboard per signal), and _expire_signal() (T+30 asyncio timer with TOCTOU race protection)
- alerting.py extended with _signal_confirm_callback and CallbackQueryHandler registered inside build_bot() before return — fulfils Mode 1 operator confirm/reject via Telegram button press
- main.py run_session() wired with all Phase 3 components: REG-02 Macro-Shock gate, DTWTransfer.compute_all_weights() called once before per-ticker loop, DTW scalar applied to raw ensemble prediction before strategy evaluation, ORB asyncio intraday task dispatched at 9:35 ET, composite sentiment injected as feature column, --train flag and graceful training-abort on no production model

## Task Commits

1. **Task 1 (RED): signal_queue failing tests** — `04f9644` (test)
2. **Task 1 (GREEN): signal_queue implementation** — `257088b` (feat)
3. **Task 2: alerting.py + main.py Phase 3 wiring** — `73f7cb1` (feat)
4. **Checkpoint STATE.md update** — `99f6baf` (docs)
5. **Bug fix: get_external_factors + alpaca news symbols type** — `1c3c96c` (fix)
6. **Bug fix: test handler count assertion updated to 3** — `2976fbe` (fix)

## Files Created/Modified

- `src/apex/infra/signal_queue.py` — stage_signals(), send_signal_cards(), _expire_signal(); full Mode 1 signal lifecycle
- `tests/infra/test_signal_queue.py` — TDD tests for stage sort order, expiry skip-when-confirmed, send card behaviour
- `src/apex/infra/alerting.py` — Extended build_bot() with _signal_confirm_callback and CallbackQueryHandler
- `src/apex/main.py` — run_session() wired with regime, REG-02 gate, DTW scalar, B&R/SDM loop, ORB dispatch, composite sentiment; --train flag; _get_features_for_ticker(), _get_sentiment_scores(), _run_training(), _orb_intraday_task(), _fetch_first_5min_candle()
- `src/apex/data/repository.py` — get_external_factors() method added (bug fix post-checkpoint)

## Decisions Made

- CallbackQueryHandler registered before build_bot() returns (not post-start) — PTB v22 handler lifecycle requirement; registering after bot_app.start() causes handlers to be dropped
- DTW scalar computed as mean(dtw_weights[ticker].values()) — mean represents how reliably source patterns transfer; defaults to 1.0 (no-op) when no DTW data available for a ticker
- Composite sentiment score not persisted to DB; injected at inference time as features_df["composite_sentiment"] — allows future re-weighting without schema changes
- _expire_signal reads get_signal_confirmed() before writing expired state; update_signal_expired() has its own IS NULL guard as double protection against TOCTOU race

## Deviations from Plan

### Post-checkpoint Bug Fixes (found during human verification, fixed outside agent)

**1. [Rule 1 - Bug] Missing get_external_factors() method in ApexRepository**
- **Found during:** Human verification (Task 3)
- **Issue:** _get_features_for_ticker() called repo.get_external_factors(ticker) but the method did not exist in repository.py, causing AttributeError
- **Fix:** get_external_factors() method added to ApexRepository — queries external_factors table and returns DataFrame
- **Files modified:** src/apex/data/repository.py
- **Verification:** Import smoke test passes; training run proceeds past feature query (aborts with "no feature data" — expected, no Phase 4 data yet)
- **Committed in:** 1c3c96c

**2. [Rule 1 - Bug] Alpaca news symbols parameter type mismatch**
- **Found during:** Human verification (Task 3)
- **Issue:** AlpacaNewsCollector passed symbols=[ticker] (list) to the API which expected symbols=ticker (string), causing no news returned silently
- **Fix:** Changed symbols=[ticker] to symbols=ticker in the Alpaca news API call
- **Files modified:** src/apex/infra/alerting.py (Alpaca collector)
- **Verification:** Alpaca news collector returns results when ticker string passed directly
- **Committed in:** 1c3c96c

**3. [Rule 1 - Bug] Test handler count assertion stale after adding CallbackQueryHandler**
- **Found during:** Human verification (Task 3) — test suite run
- **Issue:** Test asserted build_bot() registers 2 handlers (/halt, /status); after adding CallbackQueryHandler the count became 3 and the assertion failed
- **Fix:** Updated assertion to expect 3 handlers
- **Files modified:** tests/infra/test_alerting.py (or equivalent test file)
- **Verification:** All 115 tests pass after fix
- **Committed in:** 2976fbe

---

**Total deviations:** 3 post-checkpoint bug fixes (all Rule 1 — bugs surfaced during human verification)
**Impact on plan:** All fixes necessary for correctness. No scope creep. Training gracefully aborts with "no feature data" — expected behaviour since Phase 4 data pipeline has not yet populated external_factors.

## Issues Encountered

- Training run invoked via --train --dry-run exits with "no feature data" because external_factors table is empty in Phase 3. This is expected — Phase 4's data pipeline will populate external_factors for feature engineering. The abort is graceful and logged correctly.
- All 115 tests pass after the three post-checkpoint bug fixes.

## User Setup Required

None — no external service configuration required beyond what was already set up in prior phases.

## Next Phase Readiness

Phase 3 Logic Engine is complete. All five plans (03-01 through 03-05) are done:
- Regime classification at session open
- ML ensemble with MLflow model registry
- DTW transfer weights with retraining triggers
- ORB, B&R, and SDM strategies
- Signal queue, Mode 1 confirmation flow, run_session() fully wired

Phase 4 (Intelligence Layer) can begin:
- LLM narration for signal cards
- Benzinga event severity classification
- LLM cost cap enforcement
- Cloud VPS deploy, IBKR integration, TimescaleDB and AWS Secrets Manager migration
- Phase 4 data pipeline will populate external_factors — enabling actual training runs

**Blockers:** None. Phase 3 is verified and all tests pass.

---
*Phase: 03-logic-engine*
*Completed: 2026-04-27*
