"""RegimeClassifier — market regime detection for APEX Logic Engine.

Priority order (highest wins):
  1. Macro-Shock      VIX > 35
  2. High-Volatility  latest 20d ATR > 80th percentile of 252d ATR window
  3. Trending-Bullish Ljung-Box p < 0.05 on 30d returns AND positive slope
  4. Trending-Bearish Ljung-Box p < 0.05 on 30d returns AND negative slope
  5. Range-Bound      fallback

REG-01, REG-02
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from statsmodels.stats.diagnostic import acorr_ljungbox


class RegimeClassifier:
    """Classify the current market regime given VIX, ATR series, and close series."""

    MACRO_SHOCK = "Macro-Shock"
    HIGH_VOL = "High-Volatility"
    TRENDING_BULLISH = "Trending-Bullish"
    TRENDING_BEARISH = "Trending-Bearish"
    RANGE_BOUND = "Range-Bound"

    def classify(
        self,
        vix_close: float,
        close_series: pd.Series,
        atr_series: pd.Series,
    ) -> str:
        """Return the regime constant for the current market state.

        Parameters
        ----------
        vix_close:
            Most recent VIX closing value.
        close_series:
            Daily close prices. Must contain at least 31 rows for trend detection.
        atr_series:
            Pre-computed ATR values (use compute_atr or pass raw). Must contain
            at least 252 rows to compute a meaningful 80th-percentile threshold.
        """
        # --- Priority 1: Macro-Shock ---
        if vix_close > 35:
            return self.MACRO_SHOCK

        # --- Priority 2: High-Volatility ---
        p80 = float(np.percentile(atr_series.values, 80))
        if float(atr_series.iloc[-1]) > p80:
            return self.HIGH_VOL

        # --- Priority 3: Trending (Bullish or Bearish) ---
        # Use the last 31 prices to get 30 daily returns
        if len(close_series) >= 31:
            returns_30d = close_series.iloc[-31:].pct_change().dropna()
            if len(returns_30d) >= 2:
                result = acorr_ljungbox(returns_30d, lags=[1], return_df=True)
                lb_pvalue = float(result["lb_pvalue"].iloc[0])
                if lb_pvalue < 0.05:
                    slope = float(close_series.iloc[-1]) - float(close_series.iloc[-30])
                    if slope > 0:
                        return self.TRENDING_BULLISH
                    else:
                        return self.TRENDING_BEARISH

        # --- Priority 4: Range-Bound fallback ---
        return self.RANGE_BOUND

    @staticmethod
    def compute_atr(ohlcv: pd.DataFrame, window: int = 20) -> pd.Series:
        """Compute Average True Range over a rolling window.

        Parameters
        ----------
        ohlcv:
            DataFrame with columns: 'high', 'low', 'close'.
        window:
            Rolling mean period (default 20 days).

        Returns
        -------
        pd.Series of ATR values (NaN for the first ``window - 1`` rows).
        """
        high = ohlcv["high"]
        low = ohlcv["low"]
        prev_close = ohlcv["close"].shift(1)

        hl = high - low
        h_pc = (high - prev_close).abs()
        l_pc = (low - prev_close).abs()

        tr = pd.concat([hl, h_pc, l_pc], axis=1).max(axis=1)
        return tr.rolling(window).mean()
