"""DTW Transfer Weight computation for APEX Logic Engine.

Adjusts ensemble predictions for target tickers based on price-pattern
similarity to source tickers using Dynamic Time Warping.

MDL-03: DTW weights per source ticker for each target
MDL-06: Event-triggered DTW recomputation at session open (regime shift within 24h)
MDL-07: Retraining trigger conditions checked at session open
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

import numpy as np

from tslearn.metrics import dtw

if TYPE_CHECKING:
    from apex.data.repository import ApexRepository


def compute_dtw_weights(
    source_closes: dict[str, np.ndarray],
    target_close: np.ndarray,
    min_weight: float = 0.05,
) -> dict[str, float]:
    """Compute per-source DTW similarity weights for a target ticker.

    Z-scores each array before computing DTW to prevent price-magnitude bias
    (Research Pitfall 4 — raw price levels make high-priced sources dominate).

    Parameters
    ----------
    source_closes:
        Mapping of source ticker → 1-D close price array (length 63 recommended).
    target_close:
        1-D close price array for the target ticker.
    min_weight:
        Minimum weight floor applied before normalisation (default 0.05).

    Returns
    -------
    dict mapping source ticker → normalised weight, summing to 1.0.
    """

    def _zscore(arr: np.ndarray) -> np.ndarray:
        std = arr.std()
        if std == 0:
            return np.zeros_like(arr, dtype=float)
        return (arr - arr.mean()) / std

    # Z-score all arrays to remove price-magnitude dominance
    t_z = _zscore(target_close.astype(float))

    raw_weights: dict[str, float] = {}
    for name, s in source_closes.items():
        s_z = _zscore(s.astype(float))
        # tslearn DTW expects shape (n, d) — reshape to (n, 1) column vector
        dist = dtw(s_z.reshape(-1, 1), t_z.reshape(-1, 1))
        # Guard against zero distance (identical series after Z-scoring)
        dist = max(float(dist), 1e-9)
        raw_weights[name] = 1.0 / dist

    # Apply minimum weight floor with budget-aware redistribution.
    #
    # Algorithm:
    # 1. Partition sources into "floored" (raw weight too low) and "free".
    # 2. Assign exactly min_weight to each floored source.
    # 3. Distribute remaining budget (1 - n_floored * min_weight) proportionally
    #    among free sources using their raw weights.
    # 4. Repeat until no free source falls below min_weight (at most n iterations).
    #
    # This guarantees every weight >= min_weight AND sum == 1.0 exactly.
    names = list(raw_weights.keys())
    n = len(names)
    raw_arr = np.array([raw_weights[nm] for nm in names], dtype=float)

    raw_total = raw_arr.sum()
    if raw_total == 0.0:
        return {nm: 1.0 / n for nm in names}

    # Iteratively assign floor to small weights, redistribute remainder.
    floored_mask = np.zeros(n, dtype=bool)
    for _ in range(n + 1):
        free_mask = ~floored_mask
        n_floored = floored_mask.sum()
        budget = 1.0 - n_floored * min_weight

        if budget <= 0:
            # Edge case: so many floored sources that budget exhausted — uniform
            return {nm: 1.0 / n for nm in names}

        free_raw = raw_arr[free_mask]
        free_total = free_raw.sum()
        if free_total == 0.0:
            free_weights = np.full(free_mask.sum(), budget / free_mask.sum())
        else:
            free_weights = budget * (free_raw / free_total)

        # Check if any free source falls below floor
        new_below = free_weights < min_weight
        if not new_below.any():
            # Stable: build final output
            result_arr = np.full(n, min_weight)
            result_arr[free_mask] = free_weights
            return {nm: float(result_arr[i]) for i, nm in enumerate(names)}

        # Mark newly-below sources as floored and repeat
        free_indices = np.where(free_mask)[0]
        floored_mask[free_indices[new_below]] = True

    # Fallback (should not reach here): uniform weights
    return {nm: 1.0 / n for nm in names}


class DTWTransfer:
    """DTW-based transfer weight manager for the APEX ensemble.

    Recomputes per-target weights from fresh 63-day close data at every
    session open (satisfying the MDL-06 "within 24h on regime shift" trigger
    via event-triggered checks in check_retraining_triggers).

    Monthly scheduled recomputation (APScheduler aspect of MDL-06) is
    deferred per CONTEXT.md locked decision — event-triggered checks at
    session open are sufficient for Phase 3.

    Parameters
    ----------
    repo:
        ApexRepository instance for data access.
    config:
        Project config dict (from load_config). Used to look up source/target tickers.
    window_days:
        Number of trading days to use for the close series window (default 63).
    """

    def __init__(
        self,
        repo: "ApexRepository",
        config: dict,
        window_days: int = 63,
    ) -> None:
        self._repo = repo
        self._config = config
        self._window_days = window_days

    # ------------------------------------------------------------------
    # Weight computation
    # ------------------------------------------------------------------

    def compute_all_weights(
        self, as_of: datetime
    ) -> dict[str, dict[str, float]]:
        """Fetch window_days of close data and compute DTW weights for each target.

        Parameters
        ----------
        as_of:
            The 'end' boundary for the lookback window (typically today).

        Returns
        -------
        dict mapping target_ticker → {source_ticker: weight}
        """
        from apex.config import get_tickers

        start = as_of - timedelta(days=self._window_days * 2)  # extra buffer for weekends/gaps

        source_tickers = get_tickers(self._config, role="source")
        target_tickers = get_tickers(self._config, role="target")

        # Fetch close series for all source tickers
        source_closes: dict[str, np.ndarray] = {}
        for ticker in source_tickers:
            df = self._repo.get_ohlcv(ticker, start, as_of)
            if len(df) >= self._window_days:
                source_closes[ticker] = df["close"].values[-self._window_days:]

        if not source_closes:
            return {}

        # Compute weights for each target ticker
        result: dict[str, dict[str, float]] = {}
        for ticker in target_tickers:
            df = self._repo.get_ohlcv(ticker, start, as_of)
            if len(df) < self._window_days:
                continue
            target_close = df["close"].values[-self._window_days:]
            result[ticker] = compute_dtw_weights(source_closes, target_close)

        return result

    def get_target_weights(
        self, target_ticker: str, as_of: datetime
    ) -> dict[str, float]:
        """Return DTW weights for a single target ticker.

        Convenience wrapper around compute_all_weights().
        """
        all_weights = self.compute_all_weights(as_of)
        return all_weights.get(target_ticker, {})

    # ------------------------------------------------------------------
    # Retraining trigger checks (MDL-07)
    # ------------------------------------------------------------------

    def check_retraining_triggers(
        self,
        repo: "ApexRepository",
        current_vix: float,
        current_regime: str,
        accuracy_21d: float,
    ) -> bool:
        """Check whether any retraining trigger condition is active.

        Evaluated at every session open (covering the MDL-06 "regime shift
        within 24h" trigger since every session open includes a regime check).

        Conditions (any one → True):
        1. VIX > 30 for the last 3 sessions (queries internal_factors for ^VIX,
           falls back to current_vix only if history unavailable)
        2. Last 5 signal_log rows all share a non-Range-Bound regime that
           differs from current_regime (shift persisting 5+ sessions)
        3. accuracy_21d < 0.50

        Parameters
        ----------
        repo:
            ApexRepository — used for VIX history and signal_log queries.
        current_vix:
            Most recent VIX value (used as fallback if ^VIX not in internal_factors).
        current_regime:
            Current regime string (e.g. "Range-Bound").
        accuracy_21d:
            Rolling 21-day signal accuracy (float 0–1).

        Returns
        -------
        True if any retraining trigger is active, False otherwise.
        """
        # --- Condition 3: accuracy < 50% (fastest check) ---
        if accuracy_21d < 0.50:
            return True

        # --- Condition 1: VIX > 30 for 3 consecutive sessions ---
        if self._check_vix_trigger(repo, current_vix):
            return True

        # --- Condition 2: Regime shift persisting 5+ sessions ---
        if self._check_regime_shift_trigger(repo, current_regime):
            return True

        return False

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _check_vix_trigger(
        self, repo: "ApexRepository", current_vix: float
    ) -> bool:
        """Return True if VIX > 30 for the last 3 sessions.

        Queries internal_factors for ^VIX history. If fewer than 3 rows are
        available, uses current_vix for the missing slots (conservative: a
        single high reading does not trigger alone).
        """
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        start = now - timedelta(days=30)

        try:
            df = repo.get_ohlcv("^VIX", start, now)
            if len(df) >= 3:
                last_3 = df["close"].values[-3:]
                return bool(np.all(last_3 > 30))
            elif len(df) > 0:
                # Pad missing history with current_vix
                history = list(df["close"].values) + [current_vix] * (3 - len(df))
                return bool(all(v > 30 for v in history[-3:]))
        except Exception:
            pass

        # No VIX history available — use current reading only (conservative)
        # Require current_vix > 30 as a soft trigger when history is absent
        return current_vix > 30

    def _check_regime_shift_trigger(
        self, repo: "ApexRepository", current_regime: str
    ) -> bool:
        """Return True if the last 5 signal_log rows all share a single
        non-Range-Bound regime that differs from current_regime."""
        try:
            df = repo.get_signal_log(limit=5)
            if len(df) < 5:
                return False

            recent_regimes = df["regime_state"].values[:5]  # DESC order → most recent first
            unique = set(recent_regimes)

            if len(unique) != 1:
                return False  # Not uniform — no clear persisted shift

            persisted_regime = list(unique)[0]
            if persisted_regime == "Range-Bound":
                return False  # Range-Bound is not a trigger regime

            return persisted_regime != current_regime
        except Exception:
            return False
