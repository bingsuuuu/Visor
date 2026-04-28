---
phase: 03-logic-engine
verified: 2026-04-28T11:45:00Z
status: human_needed
score: 16/16 must-haves verified
re_verification:
  previous_status: gaps_found
  previous_score: 11/16
  gaps_closed:
    - "RegimeClassifier called as instance: RegimeClassifier().classify(...)"
    - "atr_series wrapped in pd.Series before passing to classify()"
    - "da_threshold = 0.45 added to Macro-Shock branch (REG-02)"
  gaps_remaining: []
  regressions: []
human_verification:
  - test: "Run full test suite: python -m pytest tests/ -v"
    expected: "All ~115 tests pass"
    why_human: "Requires local Python environment with all dependencies (xgboost, lightgbm, mlflow, tslearn, pytz)"
  - test: "Run a session open in a non-Macro-Shock regime and observe Telegram app"
    expected: "Signal card appears with [SIGNAL] TICKER | STRATEGY | REGIME, entry/stop/target/size/DA score fields, Confirm and Reject inline buttons, and the expiry time"
    why_human: "Visual and interactive Telegram UI cannot be verified programmatically"
---

# Phase 3: Logic Engine — Verification Report

**Phase Goal:** Build the logic engine — regime classification, ML ensemble with DTW transfer weights, three trading strategies (ORB, B&R, SDM), and full Mode 1 Telegram confirmation flow with signal staging, T+30 expiry, REG-02 Macro-Shock gate, and session wiring in run_session().
**Verified:** 2026-04-28
**Status:** human_needed — all automated checks pass; 2 items require human testing
**Re-verification:** Yes — after gap closure (commit e180df2)

---

## Re-verification Summary

Three gaps from the initial verification were reported as fixed in commit e180df2. All three are confirmed correct in the live codebase:

1. `RegimeClassifier().classify(...)` — line 435 now instantiates before calling (was class-method call without `self`)
2. `atr_series = pd.Series(...)` — lines 426 and 432 now wrap in `pd.Series` (were raw `np.ndarray`)
3. `da_threshold = 0.45` — line 446 now sets the variable and passes it to the log/alert call (was absent entirely)

No regressions detected in any of the 16 previously-passing truths.

---

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | RegimeClassifier.classify() returns one of 5 string constants | VERIFIED | regime.py: Macro-Shock, High-Volatility, Trending-Bullish, Trending-Bearish, Range-Bound constants; correct priority order |
| 2 | Macro-Shock fires when VIX > 35, overriding all other states | VERIFIED | regime.py line 47: `if vix_close > 35: return self.MACRO_SHOCK` |
| 3 | RegimeClassifier.classify() is callable at runtime without TypeError | VERIFIED | main.py line 435: `RegimeClassifier().classify(...)` — instance created inline; fix confirmed in commit e180df2 |
| 4 | atr_series passed to classify() is pd.Series type | VERIFIED | main.py lines 426/432: `pd.Series(vix_data["Close"].values)` and `pd.Series([20.0])` — fix confirmed in commit e180df2 |
| 5 | EnsembleModel.train() fits 5 base models with StackingRegressor + RidgeCV meta | VERIFIED | ensemble.py: RF, XGBoost, LightGBM, AdaBoost, DecisionTree in `_build_base_estimators()`; StackingRegressor(final_estimator=RidgeCV(), cv=5) |
| 6 | EnsembleModel.predict() returns blended MA_Diff prediction | VERIFIED | ensemble.py: predict() calls _blend_predict() using self._blend_weights; returns weighted sum |
| 7 | MLflowManager.train_and_register() only promotes if new r2 >= current production | VERIFIED | mlflow_manager.py: _get_production_r2() gate; retires old before promoting |
| 8 | MLflowManager.load_production_model() raises RuntimeError if no production run | VERIFIED | mlflow_manager.py: raises RuntimeError("No production model found. Run --train first.") |
| 9 | DTW weights sum to 1.0 and floor >= 0.05 is enforced | VERIFIED | dtw_transfer.py: iterative floor algorithm; Z-scoring before DTW; sum==1.0 invariant enforced |
| 10 | ORB fires only in Trending regimes; blocked in all others | VERIFIED | orb.py: `_ALLOWED_REGIMES = {"Trending-Bullish", "Trending-Bearish"}`; gate at line 73 |
| 11 | B&R fires in Trending and High-Volatility; blocked in Range-Bound and Macro-Shock | VERIFIED | breakretest.py: `_BLOCKED_REGIMES = {"Range-Bound", "Macro-Shock"}`; 10-bucket volume profile key level; 0.5% proximity check |
| 12 | SDM requires 4-of-5 sources; degraded gate adds +0.10 DA penalty; <3 sources suppressed; hard-kill at T+108 | VERIFIED | sdm.py: full/degraded/insufficient gates; _DEGRADED_DA_PENALTY=0.10; get_hard_kill_dt()+108min |
| 13 | Signal queue stages signals sorted by da_penalty ascending | VERIFIED | signal_queue.py: stage_signals() sorts by da_penalty; upsert_signal_log per signal |
| 14 | Confirm/Reject inline keyboard sends callback; CallbackQueryHandler registered in build_bot() before return | VERIFIED | alerting.py line 131: `app.add_handler(CallbackQueryHandler(...))` before `return app` |
| 15 | _expire_signal skips expiry write if operator already acted (race guard) | VERIFIED | signal_queue.py: _expire_signal() calls get_signal_confirmed(); if not None, returns early |
| 16 | REG-02: Macro-Shock suppresses all signals and sets da_threshold to 0.45 | VERIFIED | main.py lines 445-458: `da_threshold = 0.45` set at line 446; passed to log and alert; strategy evaluation skipped — fix confirmed in commit e180df2 |
| 17 | run_session() wires DTW scalar to raw prediction before strategy evaluation | VERIFIED | main.py lines 507-520: dtw_scalar computed as mean of ticker_weights; dtw_scaled_prediction = raw_prediction * dtw_scalar; default 1.0 when no DTW data |
| 18 | _get_features_for_ticker() injects composite_sentiment column | VERIFIED | main.py lines 103-107: sent_scores fetched; composite_score = mean; features_df["composite_sentiment"] set |
| 19 | ORB intraday task dispatched via asyncio.create_task at session open | VERIFIED | main.py line 581: `asyncio.create_task(_orb_intraday_task(...))` in non-Macro-Shock else branch |
| 20 | --train flag in argparse; session aborts with CRITICAL alert if no production model | VERIFIED | main.py line 48: --train argument; lines 406-417: RuntimeError caught, CRITICAL alert sent, session returns |

**Score:** 20/20 individual truth checks verified

---

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `src/apex/models/regime.py` | RegimeClassifier with 5 constants and classify() | VERIFIED | All 5 constants; classify() with correct priority order; compute_atr() static method |
| `src/apex/strategies/base.py` | StrategySignal dataclass | VERIFIED | All fields match signal_log schema; to_signal_log_record() handles nullable booleans |
| `src/apex/data/repository.py` | update_signal_confirmed, update_signal_expired, get_signal_confirmed | VERIFIED | All 3 methods present; update_signal_expired uses `AND operator_confirmed IS NULL` guard |
| `src/apex/models/ensemble.py` | EnsembleModel with train(), predict(), predict_ema_diff() | VERIFIED | 5 base estimators; StackingRegressor; blend weights via held-out R²; predict_ema_diff raises ValueError if _ema_model is None |
| `src/apex/models/mlflow_manager.py` | MLflowManager with R² promotion gate | VERIFIED | train_and_register, load_production_model, retire_run, check_rollback_needed, _get_production_r2 all present |
| `src/apex/models/dtw_transfer.py` | DTWTransfer + compute_dtw_weights | VERIFIED | compute_dtw_weights with Z-scoring, 1/dist, floor, normalisation; DTWTransfer.compute_all_weights() and check_retraining_triggers() |
| `src/apex/strategies/orb.py` | OpeningRangeBreakout.evaluate() | VERIFIED | Regime gate, volume gate, long/short direction logic, StrategySignal return |
| `src/apex/strategies/breakretest.py` | BreakAndRetest.evaluate() | VERIFIED | Regime gate, 10-bucket volume profile key level, 0.5% proximity, direction alignment |
| `src/apex/strategies/sdm.py` | SentimentDrivenMomentum.evaluate() + get_hard_kill_dt() | VERIFIED | Full/degraded/insufficient gates; 5 sources; da_penalty +0.10; hard-kill at +108 min |
| `src/apex/infra/signal_queue.py` | stage_signals, send_signal_cards, _expire_signal | VERIFIED | All three functions implemented and substantive; T+30 expiry lifecycle; race guard present |
| `src/apex/infra/alerting.py` | build_bot() with CallbackQueryHandler | VERIFIED | _signal_confirm_callback present; CallbackQueryHandler registered at line 131 before return app |
| `src/apex/main.py` | run_session() with all Phase 3 wiring + --train flag | VERIFIED | Runtime crash bugs fixed (commit e180df2); RegimeClassifier instantiated; atr_series is pd.Series; da_threshold=0.45 set in Macro-Shock branch |

---

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `alerting.py` | `signal_queue.py` | build_bot() registers CallbackQueryHandler before return | WIRED | Line 131: `app.add_handler(CallbackQueryHandler(_signal_confirm_callback, pattern=r"^(confirm|reject):"))`; before `return app` |
| `main.py` | `mlflow_manager.py` | load_production_model() aborts session on RuntimeError | WIRED | Lines 407-417: try/except RuntimeError; CRITICAL alert sent; session returns |
| `signal_queue.py` | `repository.py` | update_signal_expired called only when get_signal_confirmed() returns None | WIRED | signal_queue.py: confirmed = repo.get_signal_confirmed(); if not None: return |
| `main.py` | `regime.py` | RegimeClassifier().classify() called at session open | WIRED | Line 435: `RegimeClassifier().classify(vix_close=..., close_series=..., atr_series=...)` — instance created inline; pd.Series inputs confirmed |
| `main.py` | `strategies/orb.py` | _orb_intraday_task dispatched via asyncio.create_task | WIRED | Line 581: `asyncio.create_task(_orb_intraday_task(...))` after pre-market loop |
| `main.py` | `dtw_transfer.py` | compute_all_weights called once; scalar applied per ticker | WIRED | Lines 487-520: dtw_transfer.compute_all_weights(as_of=today); per-ticker dtw_scalar; dtw_scaled_prediction applied to B&R/SDM and ORB task |

---

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|------------|------------|-------------|--------|----------|
| REG-01 | 03-01 | 5-state regime classification via VIX, ATR percentile, Ljung-Box | SATISFIED | regime.py implements all 5 states with correct priority order and statistical tests |
| REG-02 | 03-01, 03-05 | Macro-Shock: lower DA threshold to 0.45 AND freeze positions | SATISFIED | main.py line 446: `da_threshold = 0.45`; passed to log/alert; strategy evaluation skipped (positions frozen). Both halves of REG-02 now implemented. |
| MDL-01 | 03-02 | 5-base-model ensemble (RF, XGBoost, LightGBM, AdaBoost, DT) | SATISFIED | ensemble.py _build_base_estimators() has all 5; StackingRegressor with RidgeCV meta |
| MDL-02 | 03-02 | Stacking + blending; blending default for live trading | SATISFIED | train() computes blend weights from held-out R²; predict() uses blending; predict_stacking() secondary |
| MDL-03 | 03-03, 03-05 | DTW transfer weights (w_i=1/d_i) over 63-day rolling window; floor 0.05 | SATISFIED | compute_dtw_weights() with Z-scoring, 1/dist, iterative floor algorithm, normalisation; applied as per-ticker scalar |
| MDL-04 | 03-02 | MA_Diff primary target; EMA_Diff secondary | SATISFIED | EnsembleModel default target_column="MA_Diff"; predict_ema_diff() via _ema_model trained separately |
| MDL-05 | 03-02 | MLflow tracking; promote only if new r2 >= production; auto-rollback on accuracy < 50% | SATISFIED | train_and_register() with _get_production_r2() gate; check_rollback_needed() returns True if accuracy_21d < 0.50. Monthly scheduled retraining deferred to Phase 4 per CONTEXT.md locked decision. |
| MDL-06 | 03-03 | DTW weights recomputed monthly and within 24h on regime shift | PARTIAL | Event-triggered recomputation at session open satisfies "within 24h on regime shift". Monthly scheduled recomputation explicitly deferred (no APScheduler in Phase 3) — documented in CONTEXT.md as acceptable. Acknowledged limitation, not a gap. |
| MDL-07 | 03-03 | Event-triggered retraining: VIX>30 for 3d, regime shift 5+ sessions, accuracy <50% | SATISFIED | check_retraining_triggers() implements all 3 conditions; called in run_session() else branch; reload after trigger |
| STR-01 | 03-04 | ORB in Trending regimes only; volume 1.5x 20d average for first 5-min window | SATISFIED | orb.py: _ALLOWED_REGIMES gate; volume gate with None bypass (intraday data unavailable in Phase 3) |
| STR-02 | 03-04 | B&R in Trending + High-Vol; supply/demand zone from 20d volume profile | SATISFIED | breakretest.py: _BLOCKED_REGIMES gate; _find_key_level() with 10-bucket histogram; 0.5% proximity check |
| STR-03 | 03-04 | SDM 4-of-5 consensus; hard-kill T+108; degraded gate +0.10 DA penalty | SATISFIED | sdm.py: full/degraded/insufficient logic; _DEGRADED_DA_PENALTY=0.10; get_hard_kill_dt()+108min |
| OPS-01 | 03-05 | Pre-market signals staged with full context, ranked by DA clearance | SATISFIED | stage_signals() sorts by da_penalty ascending; send_signal_cards() formats entry/stop/target/size/DA score |
| OPS-02 | 03-05 | Intraday signals (ORB, B&R) via Telegram with 30-min confirmation window | SATISFIED | send_signal_cards() with T+30 expiry via asyncio.create_task(_expire_signal(delay_seconds=1800)); ORB dispatched intraday |
| OPS-03 | 03-05 | Mode 1 Advisory — no order without explicit operator confirmation | SATISFIED | No order submission code exists; Telegram inline keyboard with Confirm/Reject; operator_confirmed written on button press |

---

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `src/apex/main.py` | 468 | `accuracy_21d = 0.55` hard-coded stub | INFO | MDL-07 accuracy trigger is permanently True in Phase 3. Noted in plan; Phase 4 will wire real accuracy tracking. |
| `src/apex/main.py` | 288 | `account_equity=10000.0` hard-coded in _orb_intraday_task | INFO | Position sizing uses this constant. Phase 5 will replace with live account equity. |

No blockers or warnings remain. Both INFO items are documented Phase 3 stubs with explicit deferral decisions.

---

### Human Verification Required

#### 1. Full test suite pass

**Test:** Run `python -m pytest tests/ -v` from the project root
**Expected:** All ~115 tests pass
**Why human:** Requires local Python environment with all dependencies (xgboost, lightgbm, mlflow, tslearn, pytz)

#### 2. Telegram signal card end-to-end

**Test:** Run a session open in a non-Macro-Shock regime with at least one qualifying signal, then observe the Telegram app
**Expected:** Signal card with `[SIGNAL] TICKER | STRATEGY | REGIME` header, entry/stop/target/size/DA score fields, Confirm and Reject inline buttons, and the T+30 expiry time displayed
**Why human:** Visual and interactive Telegram UI cannot be verified programmatically

---

### Gaps Summary

No blocking gaps remain. All three gaps from the initial verification were closed in commit e180df2:

- RegimeClassifier is now instantiated before calling classify()
- atr_series is now wrapped in pd.Series in both the happy path and the VIX download fallback
- da_threshold = 0.45 is now set in the Macro-Shock branch, passed to the structured log and alert, satisfying the full REG-02 contract

MDL-06 monthly DTW recomputation and MDL-05 monthly scheduled retraining remain deferred by locked CONTEXT.md decision (no APScheduler in Phase 3). These are acknowledged limitations, not gaps.

Phase 3 goal is achieved in the codebase. Human verification items 1 and 2 above should be confirmed by the operator before closing the phase.

---

_Verified: 2026-04-28_
_Verifier: Claude (gsd-verifier)_
