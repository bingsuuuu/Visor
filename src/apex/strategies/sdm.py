"""SentimentDrivenMomentum (SDM) strategy — STR-03.

Fires in Trending and High-Volatility regimes.
Blocked in Range-Bound and Macro-Shock.

Sentiment gate (five sources: alpaca_news, finnhub_social, stocktwits, reddit, grok):
  Full gate   (5 sources valid): require 4+ agreeing direction → fire, da_penalty=0.0
  Degraded    (3–4 sources valid): majority direction → fire, da_penalty=+0.10
  Below threshold (<3 sources valid): return None

Source validity rules:
  - A source absent from the dict counts as INVALID.
  - An explicit None value counts as INVALID.
  - A score of 0.0 is VALID but neutral (contributes to valid count, no directional vote).

Hard-kill:
  get_hard_kill_dt(signal_ts) → signal_ts + timedelta(minutes=108)
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta

from apex.strategies.base import StrategySignal

logger = logging.getLogger(__name__)

_BLOCKED_REGIMES = {"Range-Bound", "Macro-Shock"}
_SOURCES = ["alpaca_news", "finnhub_social", "stocktwits", "reddit", "grok"]

_FULL_GATE_THRESHOLD = 4        # out of 5 sources must agree
_DEGRADED_MIN_SOURCES = 3       # minimum valid sources to use degraded gate
_DEGRADED_DA_PENALTY = 0.10
_HARD_KILL_MINUTES = 108


class SentimentDrivenMomentum:
    """Evaluates the Sentiment-Driven Momentum setup.

    Regime gate:
        Blocked in Range-Bound and Macro-Shock; fires in Trending-* and
        High-Volatility.

    Sentiment gate:
        Full (5 valid):     >= 4 must agree on direction → fire (da_penalty=0.0)
        Degraded (3-4 valid): majority direction → fire  (da_penalty=0.10)
        Insufficient (<3):  return None

    Hard-kill:
        T+108 minutes from signal timestamp.
    """

    def evaluate(
        self,
        ticker: str,
        regime: str,
        sentiment_scores: dict[str, float | None],
        prediction: float,
        account_equity: float,
        entry_price: float,
    ) -> StrategySignal | None:
        """Evaluate SDM setup.

        Parameters
        ----------
        ticker:
            Instrument symbol.
        regime:
            Current regime from RegimeClassifier.
        sentiment_scores:
            Dict mapping source name → score in [-1, 1].  Absent keys and
            explicit None values are treated as invalid (unavailable).
            A score of 0.0 is valid but neutral (no directional vote).
        prediction:
            EnsembleModel directional prediction (positive=bullish, negative=bearish).
        account_equity:
            Total account equity in USD for position sizing.
        entry_price:
            Intended entry price for position sizing.

        Returns
        -------
        StrategySignal or None if conditions not met.
        """
        # --- Regime gate ---
        if regime in _BLOCKED_REGIMES:
            return None

        # --- Assess each known source ---
        valid_scores: list[float] = []
        for source in _SOURCES:
            score = sentiment_scores.get(source)
            if score is None:
                # Absent or explicit None = invalid
                continue
            valid_scores.append(float(score))

        n_valid = len(valid_scores)

        # --- Determine direction votes ---
        # Positive score = bullish vote; negative = bearish vote; 0.0 = neutral (no vote)
        bullish_votes = sum(1 for s in valid_scores if s > 0)
        bearish_votes = sum(1 for s in valid_scores if s < 0)

        # --- Gate logic ---
        da_penalty: float = 0.0
        direction: str | None = None

        if n_valid == 5:
            # Full gate: 4-of-5 must agree
            if bullish_votes >= _FULL_GATE_THRESHOLD:
                direction = "bullish"
            elif bearish_votes >= _FULL_GATE_THRESHOLD:
                direction = "bearish"
            else:
                return None  # No 4-of-5 consensus

        elif n_valid >= _DEGRADED_MIN_SOURCES:
            # Degraded gate: majority direction wins
            if bullish_votes > bearish_votes:
                direction = "bullish"
            elif bearish_votes > bullish_votes:
                direction = "bearish"
            else:
                # Tied majority → suppress
                return None
            da_penalty = _DEGRADED_DA_PENALTY

        else:
            # Fewer than 3 valid sources → suppress
            return None

        # --- Build signal ---
        stop_distance = entry_price * 0.01  # 1% of entry as default stop distance
        if direction == "bullish":
            stop_loss = entry_price - stop_distance
            target_price = entry_price + 2 * stop_distance
        else:
            stop_loss = entry_price + stop_distance
            target_price = entry_price - 2 * stop_distance

        risk_per_unit = abs(entry_price - stop_loss)
        if risk_per_unit == 0.0:
            return None

        position_size_usd = account_equity * 0.01 / risk_per_unit

        return StrategySignal(
            signal_id=str(uuid.uuid4()),
            ts=datetime.utcnow(),
            ticker=ticker,
            strategy_type="SDM",
            regime_state=regime,
            entry_price=entry_price,
            stop_loss=stop_loss,
            target_price=target_price,
            position_size_usd=position_size_usd,
            da_penalty=da_penalty,
        )

    @staticmethod
    def get_hard_kill_dt(signal_ts: datetime) -> datetime:
        """Return the hard-kill datetime at T+108 minutes.

        Parameters
        ----------
        signal_ts:
            Timestamp of the original signal (ts field on StrategySignal).

        Returns
        -------
        datetime: signal_ts + 108 minutes exactly.
        """
        return signal_ts + timedelta(minutes=_HARD_KILL_MINUTES)
