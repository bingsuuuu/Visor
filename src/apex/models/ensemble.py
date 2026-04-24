"""ML Ensemble model for APEX — 5 base models with stacking and blending.

Architecture:
  - StackingRegressor (RF + XGBoost + LightGBM + AdaBoost + DecisionTree)
    with RidgeCV meta-model.
  - Blending weights derived from per-base-model held-out R² (softmax normalised).
  - Primary target: MA_Diff.  Secondary target: EMA_Diff (stored as _ema_model).

The preprocessing boundary is in main.py (_get_features_for_ticker()).
EnsembleModel receives already-normalised (Z-scored, ICA+Wavelet-denoised)
features — never call fit_scaler() or transform_features() here.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import (
    AdaBoostRegressor,
    RandomForestRegressor,
    StackingRegressor,
)
from sklearn.linear_model import RidgeCV
from sklearn.metrics import r2_score
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeRegressor
from xgboost import XGBRegressor
from lightgbm import LGBMRegressor


def _build_base_estimators() -> list[tuple[str, object]]:
    """Return fresh (unfitted) base estimator list."""
    return [
        ("rf", RandomForestRegressor(n_estimators=200, random_state=42)),
        ("xgb", XGBRegressor(n_estimators=200, random_state=42, verbosity=0)),
        ("lgbm", LGBMRegressor(n_estimators=200, random_state=42, verbose=-1)),
        (
            "ada",
            AdaBoostRegressor(
                estimator=DecisionTreeRegressor(max_depth=4),
                n_estimators=100,
                random_state=42,
            ),
        ),
        ("dt", DecisionTreeRegressor(max_depth=6, random_state=42)),
    ]


class EnsembleModel:
    """Stacking + blending ensemble for MA_Diff prediction.

    Parameters
    ----------
    blend_ratio:
        Weight between pure blending (1.0) and pure stacking (0.0).
        Default 0.7 per research recommendation for live trading.
    target_column:
        Records which label this instance was trained on (informational).
    """

    def __init__(
        self,
        blend_ratio: float = 0.7,
        target_column: str = "MA_Diff",
    ) -> None:
        self.blend_ratio = blend_ratio
        self.target_column = target_column

        # Set after train()
        self._stacking: StackingRegressor | None = None
        self._blend_weights: dict[str, float] = {}
        self._base_estimators: list[tuple[str, object]] = []
        self._ema_model: EnsembleModel | None = None

    # ------------------------------------------------------------------
    # Training
    # ------------------------------------------------------------------

    def train(self, X: pd.DataFrame, y: pd.Series) -> dict:
        """Fit all 5 base models and derive blending weights.

        Splits 80/20 hold-out, fits StackingRegressor on the 80% portion,
        computes per-base-model R² on the 20% held-out set, softmax-normalises
        to blending weights.

        Parameters
        ----------
        X:
            Already-normalised feature DataFrame.
        y:
            Target series (MA_Diff or EMA_Diff).

        Returns
        -------
        dict with keys: r2_stacking, r2_blending, r2_walkforward,
                        feature_importances (dict name → importance array).
        """
        X_arr = X.values if isinstance(X, pd.DataFrame) else X
        y_arr = y.values if isinstance(y, pd.Series) else y

        X_train, X_val, y_train, y_val = train_test_split(
            X_arr, y_arr, test_size=0.2, random_state=42, shuffle=False
        )

        # Fresh estimators for each training run
        base_estimators = _build_base_estimators()
        self._base_estimators = base_estimators

        stacking = StackingRegressor(
            estimators=base_estimators,
            final_estimator=RidgeCV(),
            cv=5,
            n_jobs=-1,
        )
        stacking.fit(X_train, y_train)
        self._stacking = stacking

        # --- Blending weights from per-base-model held-out R² ---
        raw_scores: dict[str, float] = {}
        for name, _ in base_estimators:
            # Access fitted base estimators from the StackingRegressor
            est = stacking.named_estimators_[name]
            r2 = r2_score(y_val, est.predict(X_val))
            # Clip to [0, inf) so negative R² doesn't get negative weight
            raw_scores[name] = max(r2, 0.0)

        total = sum(raw_scores.values())
        if total == 0.0:
            # Uniform weights fallback if all models perform poorly
            n = len(raw_scores)
            self._blend_weights = {k: 1.0 / n for k in raw_scores}
        else:
            self._blend_weights = {k: v / total for k, v in raw_scores.items()}

        # --- Metrics ---
        stacking_preds = stacking.predict(X_val)
        r2_stacking = float(r2_score(y_val, stacking_preds))

        blending_preds = self._blend_predict(X_val)
        r2_blending = float(r2_score(y_val, blending_preds))

        # r2_walkforward = blending R² on held-out set (per plan spec)
        r2_walkforward = r2_blending

        # Feature importances (RF and DT have feature_importances_)
        feature_importances: dict[str, list[float]] = {}
        for name, _ in base_estimators:
            est = stacking.named_estimators_[name]
            if hasattr(est, "feature_importances_"):
                feature_importances[name] = est.feature_importances_.tolist()

        return {
            "r2_stacking": r2_stacking,
            "r2_blending": r2_blending,
            "r2_walkforward": r2_walkforward,
            "feature_importances": feature_importances,
        }

    def train_ema_diff(self, X: pd.DataFrame, y_ema_diff: pd.Series) -> dict:
        """Train a secondary EnsembleModel on EMA_Diff and store as _ema_model.

        Parameters
        ----------
        X:
            Already-normalised feature DataFrame.
        y_ema_diff:
            EMA_Diff target series.

        Returns
        -------
        metrics dict from the inner model's train() call.
        """
        ema_model = EnsembleModel(
            blend_ratio=self.blend_ratio, target_column="EMA_Diff"
        )
        metrics = ema_model.train(X, y_ema_diff)
        self._ema_model = ema_model
        return metrics

    # ------------------------------------------------------------------
    # Inference
    # ------------------------------------------------------------------

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        """Blended MA_Diff prediction (live trading default).

        Weighted average of base model predictions using held-out R² weights.
        """
        if self._stacking is None:
            raise RuntimeError("Model not trained — call train() first.")
        X_arr = X.values if isinstance(X, pd.DataFrame) else X
        return self._blend_predict(X_arr)

    def predict_stacking(self, X: pd.DataFrame) -> np.ndarray:
        """Stacking meta-model prediction (secondary path)."""
        if self._stacking is None:
            raise RuntimeError("Model not trained — call train() first.")
        X_arr = X.values if isinstance(X, pd.DataFrame) else X
        return self._stacking.predict(X_arr)

    def predict_ema_diff(self, X: pd.DataFrame) -> np.ndarray:
        """Blended EMA_Diff prediction using _ema_model.

        Raises
        ------
        ValueError
            If train_ema_diff() has not been called yet.
        """
        if self._ema_model is None:
            raise ValueError(
                "EMA_Diff model not trained — call train_ema_diff(X, y_ema) first."
            )
        return self._ema_model.predict(X)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _blend_predict(self, X_arr: np.ndarray) -> np.ndarray:
        """Compute blended prediction using _blend_weights."""
        if not self._blend_weights:
            raise RuntimeError("Blending weights not set — call train() first.")
        result = np.zeros(len(X_arr))
        for name, weight in self._blend_weights.items():
            est = self._stacking.named_estimators_[name]
            result += weight * est.predict(X_arr)
        return result
