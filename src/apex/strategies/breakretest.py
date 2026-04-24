"""BreakAndRetest (B&R) strategy — STR-02.

Fires in Trending and High-Volatility regimes.
Blocked in Range-Bound and Macro-Shock.

Key level derived from the 20-day volume profile using a 10-bucket histogram
of the OHLCV high-low range.  The price bucket with the highest total volume
is the supply/demand zone.

Entry fires when:
  - current_price is within 0.5% of the key level, AND
  - prediction direction aligns (positive prediction = bullish = long entry)
"""
from __future__ import annotations

import uuid
from datetime import datetime

import numpy as np
import pandas as pd

from apex.strategies.base import StrategySignal

_BLOCKED_REGIMES = {"Range-Bound", "Macro-Shock"}
_ZONE_PROXIMITY_PCT = 0.005   # 0.5% proximity threshold
_STOP_PCT = 0.01               # stop 1% beyond key level
_BUCKETS = 10


class BreakAndRetest:
    """Evaluates the Break-and-Retest setup using the 20-day volume profile.

    Regime gate:
        Blocked in Range-Bound and Macro-Shock; fires in Trending-* and
        High-Volatility.

    Key level:
        Highest-volume price bucket from the 20-day OHLCV (10-bucket histogram
        of the full high-low range).

    Entry condition:
        current_price within 0.5% of key level AND prediction direction aligns
        with the regime or the bullish/bearish intent.

    Signal:
        stop  = 1% beyond key level
        target = entry + 2 * (entry - stop)
    """

    def evaluate(
        self,
        ticker: str,
        regime: str,
        ohlcv_20d: pd.DataFrame,
        current_price: float,
        prediction: float,
        account_equity: float,
    ) -> StrategySignal | None:
        """Evaluate B&R setup.

        Parameters
        ----------
        ticker:
            Instrument symbol.
        regime:
            Current regime from RegimeClassifier.
        ohlcv_20d:
            20-day OHLCV DataFrame with 'high', 'low', 'close', 'volume' columns.
        current_price:
            Latest price for proximity check.
        prediction:
            EnsembleModel directional prediction (positive=bullish, negative=bearish).
        account_equity:
            Total account equity in USD for position sizing.

        Returns
        -------
        StrategySignal or None if conditions not met.
        """
        # --- Regime gate ---
        if regime in _BLOCKED_REGIMES:
            return None

        # --- Derive key level from 20-day volume profile ---
        key_level = self._find_key_level(ohlcv_20d)
        if key_level is None:
            return None

        # --- Proximity check: within 0.5% of key level ---
        proximity_pct = abs(current_price - key_level) / key_level
        if proximity_pct > _ZONE_PROXIMITY_PCT:
            return None

        # --- Direction alignment ---
        # Long setup: positive prediction (bullish)
        # Short setup: negative prediction (bearish)
        # For Trending regimes, prediction must align with the regime direction.
        # For High-Volatility, either direction is allowed.
        is_long = prediction > 0
        is_short = prediction < 0

        if regime == "Trending-Bullish" and not is_long:
            return None
        if regime == "Trending-Bearish" and not is_short:
            return None

        if not (is_long or is_short):
            return None

        # --- Build signal ---
        entry = key_level

        if is_long:
            stop = entry * (1 - _STOP_PCT)
        else:
            stop = entry * (1 + _STOP_PCT)

        risk_per_unit = abs(entry - stop)
        if risk_per_unit == 0.0:
            return None

        target = entry + 2 * (entry - stop)
        position_size_usd = account_equity * 0.01 / risk_per_unit

        return StrategySignal(
            signal_id=str(uuid.uuid4()),
            ts=datetime.utcnow(),
            ticker=ticker,
            strategy_type="B&R",
            regime_state=regime,
            entry_price=entry,
            stop_loss=stop,
            target_price=target,
            position_size_usd=position_size_usd,
            da_penalty=0.0,
        )

    @staticmethod
    def _find_key_level(ohlcv: pd.DataFrame) -> float | None:
        """Return the price level with the highest volume concentration.

        Uses a 10-bucket histogram over the full 20-day high-low price range.
        Each candle's volume is attributed to the bucket containing its
        midpoint (average of high and low).

        Returns None if the DataFrame is empty or has zero price range.
        """
        if ohlcv.empty:
            return None

        price_min = float(ohlcv["low"].min())
        price_max = float(ohlcv["high"].max())
        price_range = price_max - price_min

        if price_range == 0.0:
            return None

        # 10-bucket histogram; bucket widths are equal slices of the range
        bin_edges = np.linspace(price_min, price_max, _BUCKETS + 1)
        bucket_volumes = np.zeros(_BUCKETS)

        midpoints = (ohlcv["high"].values + ohlcv["low"].values) / 2.0
        volumes = ohlcv["volume"].values

        for midpoint, vol in zip(midpoints, volumes):
            # np.searchsorted with side='right' then -1 maps to bucket index
            idx = int(np.searchsorted(bin_edges, midpoint, side="right")) - 1
            # Clamp to valid range (handles max-price edge case)
            idx = min(idx, _BUCKETS - 1)
            idx = max(idx, 0)
            bucket_volumes[idx] += vol

        best_bucket = int(np.argmax(bucket_volumes))
        # Key level = midpoint of the highest-volume bucket
        key_level = (bin_edges[best_bucket] + bin_edges[best_bucket + 1]) / 2.0
        return float(key_level)
