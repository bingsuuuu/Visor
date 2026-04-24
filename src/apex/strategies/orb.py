"""OpeningRangeBreakout (ORB) strategy — STR-01.

Fires only in Trending-Bullish or Trending-Bearish regimes.
Requires first 5-min candle volume >= 1.5x the 20-day average for that window.

ORB volume window note (Research Pitfall 6):
    The volume comparison must be against the 20-day average of the *first 5 minutes
    of each session*, not the daily total volume.  The caller passes
    avg_5min_volume_20d pre-computed from intraday data.  If intraday data is not
    yet available (avg_5min_volume_20d=None), the gate is skipped with a warning
    rather than blocking the strategy entirely.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime

from apex.strategies.base import StrategySignal

logger = logging.getLogger(__name__)

_ALLOWED_REGIMES = {"Trending-Bullish", "Trending-Bearish"}


class OpeningRangeBreakout:
    """Evaluates the Opening Range Breakout setup on the first 5-minute candle.

    Regime gate:
        Only fires in Trending-Bullish or Trending-Bearish.

    Volume gate:
        Requires first_5min_candle['volume'] >= 1.5 * avg_5min_volume_20d.
        If avg_5min_volume_20d is None, gate is skipped (intraday data unavailable).

    Direction:
        Long  — close > high AND prediction > 0
        Short — close < low  AND prediction < 0
    """

    def evaluate(
        self,
        ticker: str,
        regime: str,
        first_5min_candle: dict,
        avg_5min_volume_20d: float | None,
        prediction: float,
        account_equity: float,
    ) -> StrategySignal | None:
        """Evaluate ORB setup.

        Parameters
        ----------
        ticker:
            Instrument symbol.
        regime:
            Current regime from RegimeClassifier.
        first_5min_candle:
            Dict with keys: 'open', 'high', 'low', 'close', 'volume'.
        avg_5min_volume_20d:
            20-day average volume of the first 5-minute bar.  Pass None to skip
            volume gate when intraday bar history is unavailable.
        prediction:
            EnsembleModel directional prediction (positive=bullish, negative=bearish).
        account_equity:
            Total account equity in USD for position sizing.

        Returns
        -------
        StrategySignal or None if conditions not met.
        """
        # --- Regime gate ---
        if regime not in _ALLOWED_REGIMES:
            return None

        # --- Volume gate ---
        candle_volume = first_5min_candle["volume"]
        if avg_5min_volume_20d is None:
            logger.warning(
                "ORB: avg_5min_volume_20d is None for %s — skipping volume gate "
                "(intraday 5-min bars unavailable; see Research Open Question 1)",
                ticker,
            )
        else:
            if candle_volume < 1.5 * avg_5min_volume_20d:
                return None

        # --- Direction ---
        high = first_5min_candle["high"]
        low = first_5min_candle["low"]
        close = first_5min_candle["close"]

        is_long_breakout = close > high and prediction > 0
        is_short_breakout = close < low and prediction < 0

        if not (is_long_breakout or is_short_breakout):
            return None

        # --- Build signal ---
        if is_long_breakout:
            entry = high
            stop = low
        else:
            entry = low
            stop = high

        risk_per_unit = abs(entry - stop)
        if risk_per_unit == 0.0:
            return None

        target = entry + 2 * (entry - stop)
        position_size_usd = account_equity * 0.01 / risk_per_unit

        return StrategySignal(
            signal_id=str(uuid.uuid4()),
            ts=datetime.utcnow(),
            ticker=ticker,
            strategy_type="ORB",
            regime_state=regime,
            entry_price=entry,
            stop_loss=stop,
            target_price=target,
            position_size_usd=position_size_usd,
            da_penalty=0.0,
        )
