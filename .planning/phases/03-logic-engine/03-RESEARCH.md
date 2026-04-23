# Phase 3: Logic Engine - Research

**Researched:** 2026-04-23
**Domain:** ML ensemble with DTW transfer learning, regime classification, trading strategies, MLflow tracking, Telegram inline keyboard confirmation
**Confidence:** MEDIUM-HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Regime Classification Thresholds**
- ATR percentile cutoff: >80th percentile (vs 252-day window) = High-Volatility regime
- Ljung-Box p-value cutoff: p < 0.05 = Trending (Bullish or Bearish); p >= 0.05 = Range-Bound
- VIX > 35 = Macro-Shock (locked by spec)
- Conflict resolution: priority hierarchy — Macro-Shock > High-Volatility > Trending-Bullish/Bearish > Range-Bound; more restrictive regime always wins
- Regime locked at session open using pre-market data; no intraday recalculation

**ML Feature Set**
- Ensemble inputs: Phase 1 preprocessed features from `external_factors` table (Z-scored, ICA+Wavelet-denoised, VIF-pruned); no raw OHLCV re-processing in model layer
- Sentiment included: composite per-ticker sentiment score from `sentiment_signals` added as an input feature (not individual source scores)
- Sample window: single-day (t) features -> predict MA_Diff on day t+1; no rolling window flattening
- Training trigger: explicit `--train` flag (`python -m apex.main --train`); session startup checks for a production model in MLflow and aborts if none found

**Telegram Confirmation UX**
- Confirmation mechanism: inline keyboard buttons (Confirm / Reject) on each signal message; handled via `CallbackQueryHandler` in python-telegram-bot
- Pre-market batch (9:25 AM ET): one message per signal, each with its own inline buttons; signals ranked by DA clearance score (lowest penalty first)
- Signal card fields: ticker, strategy type, regime state, entry/stop/target, position size ($), DA penalty score, expiry time (T+30 min)
- Expiry handling: bot edits the message to show EXPIRED and disables inline buttons; writes `veto_decision=true`, `veto_reason='expired'` to `signal_log`; no separate alert sent

**MLflow + Model Storage**
- Tracking mode: file-based (`MLFLOW_TRACKING_URI = data/mlruns/`); no server process; `mlflow ui` on demand for inspection
- Artifact location: `data/mlruns/` — alongside `data/apex.duckdb`; already covered by `.gitignore`
- Auto-rollback mechanic: tag underperforming run as `'retired'`; restore previous run tag to `'production'`; session startup always loads the `'production'`-tagged model
- Event-triggered retraining (MDL-07): check all three conditions at session open; if triggered, automatically run `--train` before proceeding; no APScheduler job needed

### Claude's Discretion
- Exact feature column names and VIF threshold used by Phase 1 preprocessing (read from `external_factors` schema at runtime)
- ORB 5-minute candle implementation details and volume window alignment
- DTW distance metric choice (standard Euclidean DTW vs other variants)
- Stacking meta-model regularisation parameters
- Exact Telegram message formatting (markdown layout, emoji choices beyond the spec'd fields)

### Deferred Ideas (OUT OF SCOPE)
- None — discussion stayed within Phase 3 scope
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| REG-01 | Classify market regime at session open into 5 states (Trending-Bullish, Trending-Bearish, Range-Bound, High-Volatility, Macro-Shock) using VIX level, 20-day ATR percentile vs 252-day history, and 30-day rolling autocorrelation (Ljung-Box) | statsmodels acorr_ljungbox + numpy percentileofscore; VIX from internal_factors or macro_sentiment |
| REG-02 | In Macro-Shock regime (VIX > 35), lower DA veto threshold to 0.45 and freeze new positions pending operator review | Regime state returned as named constant; threshold logic in signal filter layer |
| MDL-01 | Train ensemble base layer of Random Forest, XGBoost, LightGBM, AdaBoost, and Decision Tree on normalised features | scikit-learn RandomForestRegressor, AdaBoostRegressor, DecisionTreeRegressor; xgboost.XGBRegressor; lightgbm.LGBMRegressor |
| MDL-02 | Produce final predictions via stacking (linear meta-model on 5-fold CV meta-features) and blending (held-out validation set weights); blending is default for live trading | sklearn StackingRegressor + RidgeCV meta-model; manual blending weights from held-out R² scores |
| MDL-03 | Compute DTW transfer weights (w_i = 1/d_i) over 63-day rolling window from source stocks to target stocks; minimum weight floor 0.05 | tslearn.metrics.dtw(); weight formula w_i = 1/d_i, floored at 0.05 |
| MDL-04 | Use MA_Diff (5-day MA difference) as primary prediction target, EMA_Diff as secondary | Target column computed from external_factors; predictions output MA_Diff direction |
| MDL-05 | All model versions tracked in MLflow; monthly scheduled retraining; new model promoted only if walk-forward R² >= current production; auto-rollback if underperforms in first 21 live days | mlflow.set_tracking_uri("data/mlruns/"); mlflow.set_tag("status", "production"); search_runs filter by tag |
| MDL-06 | DTW weights recomputed monthly and within 24h on regime shift detection | DTW computation triggered at same time as retraining check; persisted to DuckDB or joblib file |
| MDL-07 | Event-triggered retraining if VIX > 30 for 3 consecutive days, regime shift persisting 5+ sessions, or rolling 21-day directional accuracy < 50% | Three condition checks in session startup; if any true, call train() before signal generation |
| STR-01 | ORB strategy in Trending regimes only — breakout above/below first 5-min candle with 1.5x volume confirmation | First-candle high/low from intraday OHLCV; volume comparison vs 20-day average for same 5-min window |
| STR-02 | B&R strategy in Trending and High-Volatility regimes — pullback entry to broken level; supply/demand zones from 20-day volume profile | Volume profile = OHLCV histogram aggregation; zone = price level with highest volume concentration |
| STR-03 | SDM strategy: fires when 4 of 5 directional sentiment sources agree; hard-kill at T+108 minutes; not active in Range-Bound or Macro-Shock; degraded gate if <3 sources valid | Query sentiment_signals table; majority-vote logic; APScheduler or asyncio task for T+108 expiry |
| OPS-01 | Stage all qualifying pre-market signals 4:00-9:25 AM ET with full context for operator review; signals ranked by DA score | Signal staging function called from run_session(); signals written to signal_log as veto_decision=None pending |
| OPS-02 | Intraday signals routed via Telegram with 30-min confirmation window; expired signals discarded and logged; never auto-executed | asyncio task per signal with 1800s timeout; on expiry, edit_message_reply_markup to disable buttons |
| OPS-03 | Mode 1 Advisory permanent default — no order submitted without explicit operator confirmation | Operator confirmation callback writes operator_confirmed=True to signal_log |
</phase_requirements>

---

## Summary

Phase 3 is the computational core of APEX. It wires together five distinct subsystems: (1) a rule-based regime classifier using VIX, ATR percentile, and Ljung-Box autocorrelation; (2) an ML ensemble of five base models with stacking and blending, tracked in MLflow with file-based storage; (3) DTW transfer learning that weights source-to-target stock similarity; (4) three trading strategy classes (ORB, B&R, SDM) gated by regime; and (5) a Telegram inline-keyboard confirmation flow for Mode 1 operation. All five components are wired together in `run_session()` in `main.py`, following the async pattern established in Phase 2.

The most complex integration challenge is the Telegram callback lifecycle: `CallbackQueryHandler` must be registered on `bot_app` before `await bot_app.start()` is called (the existing `build_bot()` pattern in `alerting.py` must be extended). Signal expiry (T+30 min for intraday, T at 9:25 for pre-market) requires per-signal asyncio tasks that edit the message to a disabled state when they expire. MLflow file-based tracking requires no server — just `mlflow.set_tracking_uri("data/mlruns/")` plus run tag management for production/retired lifecycle.

DTW distance computation (tslearn 0.6.4) returns a scalar per (source, target) pair over a 63-day rolling window of closing prices. The weight formula `w_i = 1/d_i` (floored at 0.05) is straightforward but must handle d_i = 0 (identical series) with a floor cap. Regime classification is purely rule-based (no ML) using statsmodels `acorr_ljungbox` and numpy `np.percentile`/`scipy.stats.percentileofscore` — both are already in the environment via statsmodels.

**Primary recommendation:** Build in wave order — RegimeClassifier → EnsembleModel/MLflowManager → DTWTransfer → Strategies → SignalQueue/TelegramConfirmation — because each layer feeds the next. Never bypass the MLflow "production" tag check at session startup.

---

## Standard Stack

### Core (all already in requirements.txt or to be added)

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| scikit-learn | >=1.5 | RandomForest, AdaBoost, DecisionTree, StackingRegressor, RidgeCV, KFold | Already installed; sklearn ecosystem standard for ensemble |
| xgboost | 3.2.0 | XGBRegressor base model | Industry standard gradient boosting; autolog support |
| lightgbm | latest | LGBMRegressor base model | Faster than XGBoost on tabular data; native sklearn API |
| mlflow | >=2.10 | Model tracking, artifact storage, run tagging | File-based tracking; no server required |
| tslearn | 0.6.4 | DTW distance computation between time series | Only Python library with production-grade DTW; sklearn-compatible |
| statsmodels | 0.14.6 | Ljung-Box test for autocorrelation | Already installed; official statsmodels function |
| numpy | >=1.26 | ATR percentile calculation, array ops | Already installed |
| pandas | >=2.0 | OHLCV data manipulation, rolling windows | Already installed |
| python-telegram-bot | 22.7 | InlineKeyboardMarkup, CallbackQueryHandler | Already installed; v22 API |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| scipy | any | `scipy.stats.percentileofscore` for ATR percentile rank | ATR percentile rank against 252-day history |
| joblib | >=1.3 | Persist DTW weights, feature column lists | Already installed; consistent with Phase 1 scaler persistence |
| asyncio | stdlib | T+30 expiry tasks, signal lifecycle | Built-in; no install needed |
| uuid | stdlib | Signal ID generation | Already used in repository.py |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| tslearn dtw | dtw-python | dtw-python simpler API but less sklearn integration; tslearn preferred |
| sklearn StackingRegressor | manual cross-val stacking | StackingRegressor handles CV correctly; manual risks data leakage |
| MLflow file-based | pickle + joblib only | MLflow provides lineage, comparison, tag-based promotion — worth the dependency |
| asyncio task for expiry | APScheduler per signal | APScheduler heavier; asyncio task + wait() is idiomatic for per-signal lifecycle |

**Installation (new dependencies only):**
```bash
pip install xgboost lightgbm mlflow tslearn scipy
```

---

## Architecture Patterns

### Recommended Project Structure

```
src/apex/
├── models/
│   ├── __init__.py
│   ├── regime.py          # RegimeClassifier — VIX, ATR percentile, Ljung-Box
│   ├── ensemble.py        # EnsembleModel — 5 base models, stacking, blending
│   ├── dtw_transfer.py    # DTWTransfer — per-ticker DTW weights
│   └── mlflow_manager.py  # MLflowManager — file-based tracking, production tag
├── strategies/
│   ├── __init__.py
│   ├── base.py            # StrategySignal dataclass; base protocol
│   ├── orb.py             # OpeningRangeBreakout
│   ├── breakretest.py     # BreakAndRetest
│   └── sdm.py             # SentimentDrivenMomentum
├── infra/
│   ├── alerting.py        # EXISTING — extend with CallbackQueryHandler
│   └── signal_queue.py    # NEW — stage signals, Telegram confirm flow, expiry
└── main.py                # EXISTING — wire all Phase 3 components after sentiment
```

### Pattern 1: Regime Classifier

**What:** Rule-based classifier that runs at session open using pre-market OHLCV data. Returns one of 5 string constants.

**When to use:** Called once at session open, result frozen for the entire session.

```python
# Source: statsmodels 0.14.6 official docs + numpy
from statsmodels.stats.diagnostic import acorr_ljungbox
import numpy as np

class RegimeClassifier:
    MACRO_SHOCK = "Macro-Shock"
    HIGH_VOL = "High-Volatility"
    TRENDING_BULLISH = "Trending-Bullish"
    TRENDING_BEARISH = "Trending-Bearish"
    RANGE_BOUND = "Range-Bound"

    def classify(
        self,
        vix_close: float,
        close_series: pd.Series,           # 252-day daily closes
        atr_series: pd.Series,             # 252-day daily ATR values
        rolling_returns: pd.Series,        # 30-day daily returns for Ljung-Box
    ) -> str:
        # Priority 1: Macro-Shock
        if vix_close > 35:
            return self.MACRO_SHOCK

        # Priority 2: High-Volatility (ATR > 80th percentile of 252-day ATR)
        atr_pct = np.percentile(atr_series.values, 80)
        if atr_series.iloc[-1] > atr_pct:
            return self.HIGH_VOL

        # Priority 3: Trending vs Range-Bound (Ljung-Box on 30-day returns)
        lb_result = acorr_ljungbox(rolling_returns.dropna(), lags=[1], return_df=True)
        lb_pvalue = lb_result["lb_pvalue"].iloc[0]

        if lb_pvalue < 0.05:
            # Trending — determine direction from price slope
            slope = close_series.iloc[-1] - close_series.iloc[-30]
            return self.TRENDING_BULLISH if slope > 0 else self.TRENDING_BEARISH

        return self.RANGE_BOUND
```

**Critical note:** The `atr_series` must be the full 252-day window to compute the 80th percentile. The current ATR is `atr_series.iloc[-1]`. ATR = rolling max of (H-L, |H-Prev_C|, |L-Prev_C|).

### Pattern 2: MLflow File-Based Tracking

**What:** Log training runs to local `data/mlruns/` directory. Tag runs with `status=production` or `status=retired`. Session startup searches for the production-tagged run.

**When to use:** At training time and at session startup model load.

```python
# Source: mlflow official docs (tracking, search runs)
import mlflow
import mlflow.sklearn
from mlflow.tracking import MlflowClient

TRACKING_URI = "data/mlruns/"
EXPERIMENT_NAME = "apex_ensemble"

def train_and_register(model, metrics: dict, run_name: str) -> str:
    mlflow.set_tracking_uri(TRACKING_URI)
    mlflow.set_experiment(EXPERIMENT_NAME)
    with mlflow.start_run(run_name=run_name) as run:
        mlflow.log_metrics(metrics)
        mlflow.sklearn.log_model(model, artifact_path="model")
        mlflow.set_tag("status", "production")
        return run.info.run_id

def load_production_model():
    """Load the run tagged status=production. Abort if none found."""
    mlflow.set_tracking_uri(TRACKING_URI)
    client = MlflowClient()
    experiment = client.get_experiment_by_name(EXPERIMENT_NAME)
    if experiment is None:
        raise RuntimeError("No MLflow experiment found. Run --train first.")
    runs = client.search_runs(
        experiment_ids=[experiment.experiment_id],
        filter_string="tags.status = 'production'",
        order_by=["start_time DESC"],
        max_results=1,
    )
    if not runs:
        raise RuntimeError("No production model found. Run --train first.")
    run = runs[0]
    model_uri = f"runs:/{run.info.run_id}/model"
    return mlflow.sklearn.load_model(model_uri), run.info.run_id

def retire_run(run_id: str) -> None:
    """Tag run as retired (used for auto-rollback)."""
    client = MlflowClient(tracking_uri=TRACKING_URI)
    client.set_tag(run_id, "status", "retired")
```

**Critical:** `search_runs` filter syntax uses single quotes: `"tags.status = 'production'"`. Double quotes inside the filter string cause MLflow to reject the query.

### Pattern 3: DTW Transfer Weights

**What:** Compute DTW distance between each source ticker's 63-day close series and each target ticker's 63-day close series. Weight = 1/distance, floored at 0.05.

```python
# Source: tslearn 0.6.4 docs (tslearn.metrics.dtw)
from tslearn.metrics import dtw
import numpy as np

def compute_dtw_weights(
    source_closes: dict[str, np.ndarray],   # {ticker: 63-day close array}
    target_ticker_close: np.ndarray,         # 63-day close array for one target
    min_weight: float = 0.05,
) -> dict[str, float]:
    """Return {source_ticker: weight} for one target ticker."""
    weights = {}
    for src_ticker, src_close in source_closes.items():
        # tslearn expects shape (n, 1) for univariate
        s = src_close.reshape(-1, 1).astype(float)
        t = target_ticker_close.reshape(-1, 1).astype(float)
        dist = dtw(s, t)
        # Guard against identical series (dist == 0)
        w = 1.0 / dist if dist > 1e-9 else 1.0 / 1e-9
        weights[src_ticker] = max(w, min_weight)
    # Normalise weights to sum to 1
    total = sum(weights.values())
    return {k: v / total for k, v in weights.items()}
```

### Pattern 4: Inline Keyboard Confirmation (Telegram)

**What:** Send one Telegram message per signal with Confirm/Reject inline buttons. Handle button press via `CallbackQueryHandler`. Edit message on expiry to disable buttons.

**Critical constraint:** `add_handler(CallbackQueryHandler(...))` must be called on `bot_app` **before** `await bot_app.start()`. The existing `build_bot()` function in `alerting.py` is the right place to add it.

```python
# Source: python-telegram-bot v22.7 official docs
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import CallbackQueryHandler

def build_signal_keyboard(signal_id: str) -> InlineKeyboardMarkup:
    keyboard = [[
        InlineKeyboardButton("Confirm", callback_data=f"confirm:{signal_id}"),
        InlineKeyboardButton("Reject",  callback_data=f"reject:{signal_id}"),
    ]]
    return InlineKeyboardMarkup(keyboard)

async def signal_callback(update, context):
    query = update.callback_query
    await query.answer()          # Must call first — acknowledges button press
    action, signal_id = query.data.split(":", 1)
    repo = context.bot_data["repo"]
    if action == "confirm":
        repo.update_signal_confirmed(signal_id, confirmed=True)
        await query.edit_message_text(
            text=query.message.text + "\n\nSTATUS: CONFIRMED",
            reply_markup=None,    # Remove keyboard after decision
        )
    else:
        repo.update_signal_confirmed(signal_id, confirmed=False)
        await query.edit_message_text(
            text=query.message.text + "\n\nSTATUS: REJECTED",
            reply_markup=None,
        )

# In build_bot() — add before returning app:
# app.add_handler(CallbackQueryHandler(signal_callback, pattern=r"^(confirm|reject):"))
```

**Expiry pattern (T+30 min):**
```python
async def _expire_signal(bot, chat_id, message_id, signal_id, repo, delay_seconds):
    await asyncio.sleep(delay_seconds)
    # Edit message to show expired state
    try:
        await bot.edit_message_reply_markup(
            chat_id=chat_id,
            message_id=message_id,
            reply_markup=None,     # Removes inline keyboard
        )
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text="[EXPIRED] Signal expired — no action taken.",
        )
    except Exception:
        pass  # Message may already be edited by operator
    repo.update_signal_expired(signal_id)

# Called after sending each signal message:
# asyncio.create_task(_expire_signal(bot, chat_id, msg.message_id, signal_id, repo, 1800))
```

**Warning:** `edit_message_text` and `edit_message_reply_markup` cannot both be called on the same message in sequence without re-fetching — use `edit_message_text` with `reply_markup=None` to do both atomically.

### Pattern 5: StackingRegressor for Ensemble

```python
# Source: scikit-learn 1.5+ docs (ensemble module)
from sklearn.ensemble import (
    RandomForestRegressor, AdaBoostRegressor, StackingRegressor
)
from sklearn.tree import DecisionTreeRegressor
from sklearn.linear_model import RidgeCV
from xgboost import XGBRegressor
from lightgbm import LGBMRegressor

base_estimators = [
    ("rf",      RandomForestRegressor(n_estimators=200, random_state=42)),
    ("xgb",     XGBRegressor(n_estimators=200, random_state=42, verbosity=0)),
    ("lgbm",    LGBMRegressor(n_estimators=200, random_state=42, verbose=-1)),
    ("ada",     AdaBoostRegressor(
                    estimator=DecisionTreeRegressor(max_depth=4),
                    n_estimators=100, random_state=42
                )),
    ("dt",      DecisionTreeRegressor(max_depth=6, random_state=42)),
]

stacking_model = StackingRegressor(
    estimators=base_estimators,
    final_estimator=RidgeCV(),       # Linear meta-model with built-in alpha tuning
    cv=5,
    passthrough=False,               # Only meta-features as input to final estimator
)
```

### Anti-Patterns to Avoid

- **Registering CallbackQueryHandler after `bot_app.start()`:** Handlers added after `start()` are not picked up by the polling loop in the `async with bot_app:` pattern. Always add handlers in `build_bot()` before returning.
- **Computing ATR percentile against today's ATR only:** The percentile must be computed across the full 252-day rolling window (`np.percentile(atr_252d_array, 80)`), not as a single-value comparison.
- **Calling MLflow `log_model` without setting tracking URI first:** `mlflow.set_tracking_uri()` must be called before any mlflow API. If omitted, MLflow defaults to `./mlruns/` relative to CWD which may differ between training and inference calls.
- **Using `edit_message_text` on already-expired messages:** Telegram raises `BadRequest: Message is not modified` if the text is identical. Always catch `TelegramError` around edits.
- **Fitting scaler inside the model layer:** The scaler is already fitted and persisted in Phase 1 (`preprocessing.py`). The model layer must load it via `load_scaler()` and call `transform_features()` — never call `fit_scaler()` in the model layer.
- **Using sklearn TimeSeriesSplit for walk-forward:** Phase 1 decision locked — use the existing `walk_forward_windows()` in `backtest.py` which implements fixed-window rolling walk-forward.
- **Materialising composite sentiment score:** Phase 2 decision — Phase 3 queries `sentiment_signals` directly and computes a per-call composite. Do not cache or persist a composite score column.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| DTW distance | Custom warping loop | `tslearn.metrics.dtw()` | Edge cases in boundary conditions, complexity O(nm); tslearn is C-optimised |
| Time series autocorrelation | Manual ACF computation | `statsmodels.stats.diagnostic.acorr_ljungbox` | Ljung-Box is a specific statistical test with chi-square distribution; hand-rolling misses degrees of freedom correction |
| 5-fold CV stacking | Manual loop over folds | `sklearn.ensemble.StackingRegressor` | Data leakage risk if folds not properly isolated; StackingRegressor handles this correctly by design |
| Model versioning | pickle + timestamp filenames | MLflow run tags | MLflow provides atomic tag promotion, run comparison, artifact lineage — file naming is error-prone at rollback |
| Inline button expiry | APScheduler job per signal | `asyncio.create_task` + `asyncio.sleep` | Already inside async context; no scheduler overhead; task is cancelled automatically when session ends |
| ATR calculation | Manual True Range computation | `pandas` rolling window + max | True Range = max(H-L, abs(H-prev_C), abs(L-prev_C)) — pandas vectorised is cleaner |

**Key insight:** The ML stacking is the highest-risk hand-roll target. Cross-validation leakage in stacking produces models that appear to perform well in training but fail in walk-forward validation. Always use `StackingRegressor` with `cv=5`.

---

## Common Pitfalls

### Pitfall 1: CallbackQueryHandler Not Firing

**What goes wrong:** Inline buttons send callback queries but the handler never fires; button appears stuck.

**Why it happens:** `add_handler(CallbackQueryHandler(...))` was called after `await bot_app.start()`. The existing `run_session()` pattern in `main.py` starts the bot with `async with bot_app: await bot_app.start()`. Handlers must be registered on the Application object before `start()` is awaited.

**How to avoid:** Add all `CallbackQueryHandler` registrations inside `build_bot()` in `alerting.py`, not in `run_session()`. Pass needed context via `context.bot_data` (already used for `repo`).

**Warning signs:** Button press triggers no log output from the callback function; Telegram client shows spinner then stops.

### Pitfall 2: MLflow Production Tag Not Found at Startup

**What goes wrong:** Session aborts with "No production model found" even after training completed.

**Why it happens:** Training set `MLFLOW_TRACKING_URI` to a relative path (`data/mlruns/`) but session startup resolves the CWD differently (e.g., run from project root vs src/). MLflow creates a new empty tracking store instead of finding existing runs.

**How to avoid:** Always set the tracking URI to an absolute path resolved at runtime using `Path(__file__).parent.parent.parent / "data" / "mlruns"`. Or add `MLFLOW_TRACKING_URI` as an env var in `.env` alongside other secrets, following the established Settings pattern.

**Warning signs:** `data/mlruns/` directory contains nested empty folders; `mlflow ui` shows no experiments.

### Pitfall 3: Ljung-Box on Returns vs Prices

**What goes wrong:** Regime always classified as Trending because autocorrelation appears strong.

**Why it happens:** `acorr_ljungbox` is run on raw price levels instead of returns. Price levels are non-stationary and show spurious autocorrelation by definition.

**How to avoid:** Compute `rolling_returns = close_series.pct_change().dropna()` before passing to `acorr_ljungbox`. Use the 30 most recent return observations (`rolling_returns.iloc[-30:]`).

**Warning signs:** lb_pvalue always near 0.0 regardless of market conditions.

### Pitfall 4: DTW on Non-Normalised Series

**What goes wrong:** Source stocks (AAPL ~$180) dominate DTW distance over cheaper target stocks (AMD ~$100) purely due to price magnitude, not pattern similarity.

**Why it happens:** DTW measures Euclidean distances between aligned points. Raw price levels have different magnitudes; a 1% move in AAPL is numerically larger than a 1% move in AMD.

**How to avoid:** Z-score each 63-day window before computing DTW: `s = (s - s.mean()) / s.std()`. This makes distance reflect pattern shape, not price magnitude.

**Warning signs:** Source weights are consistently dominated by the highest-priced stock.

### Pitfall 5: Signal Expiry Race with Operator Action

**What goes wrong:** Operator confirms a signal 1 second before the 30-minute asyncio expiry task fires. Both the expiry and the confirmation try to edit the same Telegram message and write to `signal_log`, causing duplicate writes and a confusing UI state.

**Why it happens:** asyncio.create_task for expiry runs concurrently; there is no mutex protecting the signal state.

**How to avoid:** Check `signal_log` before applying expiry: `if repo.get_signal_confirmed(signal_id) is not None: return` (i.e., operator already acted). Also catch `telegram.error.BadRequest` on `edit_message_text` — Telegram will reject edits on already-modified messages.

**Warning signs:** `signal_log` has both `operator_confirmed=True` and `veto_reason='expired'` for the same signal_id.

### Pitfall 6: ORB Volume Window Mismatch

**What goes wrong:** Volume confirmation fires false positives because the 20-day average volume is computed over the full trading day, not the first 5-minute candle window.

**Why it happens:** The spec says "1.5× 20-day average volume for same 5-minute window." If you average daily volume and compare to 5-minute volume, the 5-minute candle will almost always exceed 1.5× the daily average divided by 78 (approximate 5-min candles per day).

**How to avoid:** The volume comparison must be against the 20-day average of the *first 5 minutes of each session* — not the daily total. This requires intraday historical data bucketed by time-of-day.

**Warning signs:** ORB signals fire on virtually every trending day.

### Pitfall 7: Missing `--train` Flag Handling in main.py

**What goes wrong:** Operator adds `--train` to CLI but nothing happens because `_parse_args()` doesn't recognise it and the existing argparse falls through.

**Why it happens:** `main.py` currently only handles `--dry-run` and `--ingest-only`. The `--train` flag must be added to the parser.

**How to avoid:** Add `parser.add_argument("--train", action="store_true")` and add a training branch in `run_session()` that runs before signal staging.

---

## Code Examples

### Regime: ATR Calculation

```python
# Source: standard True Range formula; pandas rolling
def compute_atr(ohlcv: pd.DataFrame, window: int = 20) -> pd.Series:
    """True Range = max(H-L, |H-prev_C|, |L-prev_C|). ATR = rolling mean."""
    high = ohlcv["high"]
    low = ohlcv["low"]
    prev_close = ohlcv["close"].shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.rolling(window).mean()
```

### Regime: Full Classify Call

```python
# Confirmed against statsmodels 0.14.6 acorr_ljungbox signature
from statsmodels.stats.diagnostic import acorr_ljungbox

result = acorr_ljungbox(returns_30d, lags=[1], return_df=True)
lb_pvalue = result["lb_pvalue"].iloc[0]
# p < 0.05 → reject null (no autocorrelation) → Trending
```

### MLflow: Training Run

```python
import mlflow
import mlflow.sklearn

mlflow.set_tracking_uri("data/mlruns/")  # Relative — resolve to abs in practice
mlflow.set_experiment("apex_ensemble")

with mlflow.start_run(run_name="ensemble_v1") as run:
    model.fit(X_train, y_train)
    mlflow.log_metric("r2_walkforward", r2_score)
    mlflow.sklearn.log_model(model, artifact_path="model")
    mlflow.set_tag("status", "production")
    run_id = run.info.run_id
```

### MLflow: Search for Production Run

```python
from mlflow.tracking import MlflowClient

client = MlflowClient(tracking_uri="data/mlruns/")
exp = client.get_experiment_by_name("apex_ensemble")
runs = client.search_runs(
    experiment_ids=[exp.experiment_id],
    filter_string="tags.status = 'production'",   # Single quotes inside string
    order_by=["start_time DESC"],
    max_results=1,
)
```

### Telegram: Register Handler in build_bot()

```python
# In alerting.py build_bot() — add before `return app`
from telegram.ext import CallbackQueryHandler

async def _signal_confirm_callback(update, context):
    query = update.callback_query
    await query.answer()
    # parse query.data, update signal_log via context.bot_data["repo"]
    ...

app.add_handler(CallbackQueryHandler(
    _signal_confirm_callback,
    pattern=r"^(confirm|reject):"
))
```

### Signal Card Message Format

```
[SIGNAL] TSLA | ORB | Trending-Bullish
Entry: $245.50 | Stop: $241.00 | Target: $254.00
Size: $1,020 | DA Score: 0.38 | Expires: 09:55 ET
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| MLflow Model Registry (stage: Production) | Run-level tags (`status=production`) | MLflow 2.9+ deprecated stage aliases | Registry stages are now aliases; tag-based is the recommended simple approach for file-based tracking |
| `AdaBoostClassifier` with decision stumps | `AdaBoostRegressor` with `DecisionTreeRegressor(max_depth=4)` | sklearn 1.2+ | MA_Diff is a regression target, not classification |
| `mlflow.pyfunc.log_model` | `mlflow.sklearn.log_model` | N/A | sklearn flavor provides native `predict()` interface without wrapper |
| Manual cross-val stacking | `sklearn.ensemble.StackingRegressor` | sklearn 0.22+ (2019) | StackingRegressor has been stable and preferred since 2020 |

**Deprecated/outdated:**
- MLflow Model Registry stage-based promotion (`Production`, `Staging`, `Archived`): replaced by tag-based management in MLflow 2.x file-based workflows
- `python-telegram-bot` v13 `run_async=True`: replaced by native `async def` in v20+; v22.7 is fully async
- `acorr_ljungbox(..., return_df=False)`: deprecated; always use `return_df=True` to get a DataFrame with named columns

---

## Integration Points with Existing Code

### main.py Extension

The `run_session()` coroutine is where all Phase 3 components wire together, after `collect_all_sentiment()` and before the final INFO alert:

```python
# AFTER collect_all_sentiment():
# 1. Check event-triggered retraining conditions (MDL-07)
# 2. Load production model (aborts if none found unless --train passed)
# 3. Classify regime
# 4. For each target ticker: compute ML prediction, apply strategy gates
# 5. Stage qualifying signals in signal_log
# 6. Send signal cards via Telegram with inline keyboards
# 7. Launch per-signal expiry asyncio tasks
```

The `--train` flag branch must run retraining *before* the model load check.

### alerting.py Extension

`build_bot()` must be extended to register `CallbackQueryHandler`. No structural changes — just add `app.add_handler(CallbackQueryHandler(...))` before `return app`. The existing `bot_data["repo"]` pattern provides the repository to the callback.

### repository.py Extension

Two new methods needed:
- `update_signal_confirmed(signal_id, confirmed: bool)` — sets `operator_confirmed`
- `update_signal_expired(signal_id)` — sets `veto_decision=True`, `veto_reason='expired'`
- `get_signal_confirmed(signal_id) -> bool | None` — reads current state to prevent expiry/confirm race

### config.py Extension

Add `MLFLOW_TRACKING_URI` to Settings (with `os.environ.get("MLFLOW_TRACKING_URI", "data/mlruns/")`). Consistent with the frozen dataclass pattern.

---

## Open Questions

1. **Intraday OHLCV for ORB first 5-minute candle**
   - What we know: `internal_factors` table stores daily OHLCV; the Alpaca WebSocket (Phase 1) streams real-time bars
   - What's unclear: Whether 5-minute intraday bars are available in `internal_factors` or must be requested separately from Alpaca historical API at market open
   - Recommendation: At ORB implementation time, check whether the Phase 1 WebSocket stores sub-daily bars; if not, use Alpaca REST API `get_bars(timeframe=TimeFrame.Minute, limit=1)` for the first bar after 9:30 ET

2. **VIX source for regime classification**
   - What we know: VIX is referenced in the spec but no VIX ticker appears in `config.yaml` or `internal_factors` schema
   - What's unclear: Whether VIX is stored in `internal_factors` (as a synthetic ticker like `^VIX`), fetched from yfinance at session open, or assumed to be in `macro_sentiment`
   - Recommendation: At RegimeClassifier implementation time, add `^VIX` as a special-case yfinance fetch at session open; store latest VIX close in a session variable (not the DB, since it's ephemeral)

3. **Blending weight computation for MDL-02**
   - What we know: Blending uses held-out validation set weights; stacking uses 5-fold CV
   - What's unclear: Whether blending weights are stored in MLflow artifacts alongside the stacking model, or computed fresh at inference time
   - Recommendation: Persist blending weights as a JSON artifact in the MLflow run; load them alongside the stacking model at session startup

4. **DA penalty computation (SAFE-01) boundary**
   - What we know: DA scoring is Phase 5; SAFE-01 is listed there
   - What's unclear: Phase 3 signal cards show `da_penalty` — is a placeholder (0.0) acceptable in Phase 3, or does a minimal DA stub need to exist?
   - Recommendation: Use `da_penalty=0.0` and `veto_decision=False` as stubs in Phase 3; signal_log schema already supports these fields

---

## Sources

### Primary (HIGH confidence)
- statsmodels 0.14.6 official docs — `acorr_ljungbox` function signature, parameters, return DataFrame
- scikit-learn 1.8.0 official docs — `StackingRegressor`, `AdaBoostRegressor`, `RandomForestRegressor` APIs
- python-telegram-bot v22.7 GitHub — inline keyboard example, CallbackQueryHandler pattern
- MLflow tracking docs — file-based URI, `search_runs` tag filter syntax

### Secondary (MEDIUM confidence)
- tslearn 0.8.1 readthedocs — DTW function signature; `dtw(s, t)` returns scalar distance
- MLflow GitHub discussions — tag-based production tagging pattern (tag `status=production`)
- pypi.org xgboost 3.2.0, lightgbm latest — current stable versions confirmed
- WebFetch python-telegram-bot inline example — `query.answer()`, `edit_message_text`, keyboard structure

### Tertiary (LOW confidence)
- WebSearch: ORB volume window alignment ("20-day average for same 5-minute window") — not officially documented; inferred from spec language; needs validation at implementation
- WebSearch: blending weight persistence pattern — no authoritative source found; open question above

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all libraries verified via PyPI, official docs, existing requirements.txt
- Architecture: HIGH — patterns directly derived from existing codebase structure and locked decisions
- Pitfalls: MEDIUM — Telegram callback lifecycle and MLflow URI path issue verified; volume window and signal race are logical inferences from the spec
- DTW weights: MEDIUM — tslearn API confirmed; weight normalisation formula is implementation-defined per spec

**Research date:** 2026-04-23
**Valid until:** 2026-05-23 (stable libraries; MLflow and python-telegram-bot release frequently but APIs are stable)
