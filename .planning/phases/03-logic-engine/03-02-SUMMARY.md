---
phase: 03-logic-engine
plan: "02"
subsystem: models
tags: [ensemble, xgboost, lightgbm, mlflow, stacking, blending, r2-promotion-gate, tdd]

requires:
  - phase: 03-logic-engine
    plan: "01"
    provides: RegimeClassifier, StrategySignal, Settings.mlflow_tracking_uri

provides:
  - EnsembleModel with train(), predict(), predict_stacking(), train_ema_diff(), predict_ema_diff()
  - MLflowManager with train_and_register(), load_production_model(), retire_run(), check_rollback_needed()
  - R² promotion gate (new model only tagged production if r2_walkforward >= current production r2)
  - blending_weights.json artifact persisted to each MLflow run

affects: [03-03, 03-04, 03-05, 04-intelligence-layer]

tech-stack:
  added: [xgboost>=3.2.0, lightgbm>=4.0, mlflow>=2.10]
  patterns:
    - "Blending weights derived from softmax-normalised per-base-model held-out R² on 20% validation split"
    - "R² promotion gate: _get_production_r2() reads metric history from current production run; returns 0.0 on first training"
    - "_normalise_uri() converts bare Windows paths to file:/// URI — MLflow rejects bare paths (scheme 'c' on Windows)"
    - "StackingRegressor fitted on 80% train split; base model R² evaluated on held-out 20% for blending weights"
    - "EMA_Diff secondary target stored as self._ema_model (separate EnsembleModel instance, lazily trained)"
    - "TDD cycle: RED commit then GREEN commit"

key-files:
  created:
    - src/apex/models/ensemble.py
    - src/apex/models/mlflow_manager.py
    - tests/models/test_ensemble.py
  modified:
    - src/apex/models/__init__.py
    - requirements.txt

key-decisions:
  - "_normalise_uri() converts bare Windows paths to file:/// URI — MLflow's URI scheme detector splits on ':' so 'C:\\path' produces scheme 'c' which MLflow rejects"
  - "r2_walkforward metric = blending R² on held-out 20% set — consistent, reproducible baseline for promotion comparisons"
  - "Blending weights clipped to max(r2, 0.0) before softmax normalisation — negative R² base models get zero weight rather than negative weight"
  - "tracking_dir fixture yields Path.as_uri() (file:///...) — tests must use normalised URI to avoid same Windows path bug"
  - "check_rollback_needed() uses _run_id (underscore prefix) parameter name — run_id is reserved for future per-run threshold logic; callers pass it for forward compatibility"

metrics:
  duration: 12min
  completed: 2026-04-24
  tasks: 2
  files: 5
---

# Phase 3 Plan 02: ML Ensemble with MLflow Tracking Summary

**StackingRegressor with 5 base models (RF/XGB/LGBM/AdaBoost/DT), softmax blending weights from held-out R², and MLflow file-based tracking with R² promotion gate preventing regressions**

## Performance

- **Duration:** ~12 min
- **Started:** 2026-04-24T00:54:17Z
- **Completed:** 2026-04-24T01:06:22Z
- **Tasks:** 2 (RED + GREEN TDD cycle)
- **Files modified:** 5

## Accomplishments

- EnsembleModel fits 5-base StackingRegressor (RF, XGBoost, LightGBM, AdaBoost, DecisionTree) with RidgeCV meta-model; blending weights from per-base-model R² on held-out 20% set; primary target MA_Diff, secondary EMA_Diff via lazy `_ema_model`
- MLflowManager wraps file-based MLflow tracking: R² promotion gate (new run promoted only if r2_walkforward >= current production run's r2_walkforward), blending_weights.json artifact, production/retired tag lifecycle, RuntimeError on missing production model
- `_normalise_uri()` static method converts bare Windows paths to `file:///` URIs, fixing MLflow URI scheme rejection on Windows
- 10 TDD tests: 5 EnsembleModel + 5 MLflowManager — all RED first, all GREEN after implementation

## Task Commits

Each task was committed atomically:

1. **test(03-02): add failing tests for EnsembleModel and MLflowManager** - `9842027` (RED phase)
2. **feat(03-02): implement EnsembleModel and MLflowManager (GREEN phase)** - `aee73fb` (GREEN phase)

## Files Created/Modified

- `src/apex/models/ensemble.py` — EnsembleModel with train(), predict(), predict_stacking(), train_ema_diff(), predict_ema_diff(); _blend_predict() internal helper; _build_base_estimators() factory
- `src/apex/models/mlflow_manager.py` — MLflowManager with full production tag lifecycle, R² promotion gate, _normalise_uri() Windows fix, _retire_current_production() atomic retirement before promotion
- `src/apex/models/__init__.py` — Exports EnsembleModel and MLflowManager
- `tests/models/test_ensemble.py` — 10 tests (TDD RED→GREEN); tracking_dir fixture yields file:/// URI
- `requirements.txt` — Added xgboost>=3.2.0, lightgbm>=4.0, mlflow>=2.10

## Decisions Made

- `_normalise_uri()` added to handle bare Windows paths — MLflow's URI scheme detector splits on `:` so `C:\path` produces scheme `c` which is unrecognised; `Path.as_uri()` produces correct `file:///C:/path` form
- `r2_walkforward` is blending R² on the held-out 20% validation set — reproducible, no data leakage, consistent across runs for fair promotion comparisons
- Blending weight computation clips negative R² to 0.0 before normalisation — a base model that performs worse than the mean should contribute zero weight, not a negative (subtractive) weight
- `_ema_model` is None by default and only initialised via `train_ema_diff()` — raises ValueError with clear message if caller tries `predict_ema_diff()` without training; avoids silent fallback to wrong predictions
- `check_rollback_needed()` parameter renamed `_run_id` — the run_id is passed for forward compatibility (future per-run threshold config) but the current threshold check (accuracy < 0.50) is global; the underscore prefix suppresses the unused-parameter lint warning correctly

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed bare Windows path rejection by MLflow**
- **Found during:** Task 2 (GREEN phase, first test run)
- **Issue:** MLflow's URI scheme detector splits on `:`, so `C:\Users\...\tmp...` produces scheme `c` — MLflow rejects with `UnsupportedModelRegistryStoreURIException: got unsupported URI`; all 5 MLflow tests failed
- **Fix:** Added `_normalise_uri()` static method using `Path(uri).as_uri()` to convert bare paths to `file:///` URIs; updated `tracking_dir` test fixture to yield `Path(d).as_uri()` instead of raw `tempfile.mkdtemp()` path
- **Files modified:** `src/apex/models/mlflow_manager.py`, `tests/models/test_ensemble.py`
- **Commit:** `aee73fb`

## Issues Encountered

- `UserWarning: X does not have valid feature names` from LightGBM on prediction — benign; LightGBM was trained with named DataFrame columns but inference uses numpy arrays (the plan's preprocessing boundary means callers may pass either). No correctness impact.
- MLflow `FutureWarning` about file-based tracking deprecation (Feb 2026) — noted; file store is intentional for Phase 3 (no infra overhead). Migration to SQLite backend is a Phase 6/7 concern.
- `DeprecationWarning` from `codecs.open()` in MLflow internals — not our code; no action needed.

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness

- Plans 03-05 can import EnsembleModel and call `model.predict(X)` for MA_Diff predictions
- MLflowManager.load_production_model() is the session startup gate — raises RuntimeError if no model trained yet
- EnsembleModel.predict_ema_diff() available for strategies using EMA_Diff secondary target (MDL-04)
- No blockers for Phase 3 Plans 03-05

---
*Phase: 03-logic-engine*
*Completed: 2026-04-24*
