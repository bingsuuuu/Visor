"""TDD tests for OpeningRangeBreakout strategy (STR-01).

RED phase — all tests must fail before implementation.
"""
import pytest
from apex.strategies.orb import OpeningRangeBreakout
from apex.strategies.base import StrategySignal


@pytest.fixture
def orb():
    return OpeningRangeBreakout()


def _first_candle(open_=100.0, high=105.0, low=95.0, close=106.0, volume=1500.0):
    return {"open": open_, "high": high, "low": low, "close": close, "volume": volume}


def test_orb_regime_gate_range_bound(orb):
    """Range-Bound regime → returns None (blocked)."""
    candle = _first_candle(close=106.0)
    result = orb.evaluate(
        ticker="AAPL",
        regime="Range-Bound",
        first_5min_candle=candle,
        avg_5min_volume_20d=1000.0,
        prediction=0.5,
        account_equity=100_000.0,
    )
    assert result is None


def test_orb_regime_gate_high_vol(orb):
    """High-Volatility regime → returns None (blocked)."""
    candle = _first_candle(close=106.0)
    result = orb.evaluate(
        ticker="AAPL",
        regime="High-Volatility",
        first_5min_candle=candle,
        avg_5min_volume_20d=1000.0,
        prediction=0.5,
        account_equity=100_000.0,
    )
    assert result is None


def test_orb_regime_gate_macro_shock(orb):
    """Macro-Shock regime → returns None (blocked)."""
    candle = _first_candle(close=106.0)
    result = orb.evaluate(
        ticker="AAPL",
        regime="Macro-Shock",
        first_5min_candle=candle,
        avg_5min_volume_20d=1000.0,
        prediction=0.5,
        account_equity=100_000.0,
    )
    assert result is None


def test_orb_volume_gate(orb):
    """Volume below 1.5x threshold → returns None."""
    # avg_5min_volume_20d=1000, so threshold=1500; volume=1400 fails
    candle = _first_candle(close=106.0, volume=1400.0)
    result = orb.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        first_5min_candle=candle,
        avg_5min_volume_20d=1000.0,
        prediction=0.5,
        account_equity=100_000.0,
    )
    assert result is None


def test_orb_fires_trending_bullish(orb):
    """Trending-Bullish + volume OK + prediction > 0 → StrategySignal with strategy_type='ORB'."""
    # close > high means long breakout: close=106 > high=105
    candle = _first_candle(open_=100.0, high=105.0, low=95.0, close=106.0, volume=2000.0)
    result = orb.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        first_5min_candle=candle,
        avg_5min_volume_20d=1000.0,
        prediction=0.5,
        account_equity=100_000.0,
    )
    assert result is not None
    assert isinstance(result, StrategySignal)
    assert result.strategy_type == "ORB"
    assert result.ticker == "AAPL"
    assert result.regime_state == "Trending-Bullish"


def test_orb_fires_trending_bearish_short(orb):
    """Trending-Bearish + close < low + prediction < 0 → short signal."""
    # close < low means short breakout: close=94 < low=95
    candle = _first_candle(open_=100.0, high=105.0, low=95.0, close=94.0, volume=2000.0)
    result = orb.evaluate(
        ticker="AAPL",
        regime="Trending-Bearish",
        first_5min_candle=candle,
        avg_5min_volume_20d=1000.0,
        prediction=-0.5,
        account_equity=100_000.0,
    )
    assert result is not None
    assert result.strategy_type == "ORB"
    # entry = low of first candle (short breakout level)
    assert result.entry_price == 95.0


def test_orb_no_direction_match(orb):
    """Trending-Bullish but close inside range and prediction < 0 → None (no breakout)."""
    # close=102 is inside high=105/low=95, no breakout signal
    candle = _first_candle(open_=100.0, high=105.0, low=95.0, close=102.0, volume=2000.0)
    result = orb.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        first_5min_candle=candle,
        avg_5min_volume_20d=1000.0,
        prediction=0.5,
        account_equity=100_000.0,
    )
    assert result is None


def test_orb_volume_none_skips_gate(orb):
    """avg_5min_volume_20d=None → volume gate skipped, signal may fire."""
    candle = _first_candle(close=106.0, volume=100.0)  # volume would fail if gate active
    result = orb.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        first_5min_candle=candle,
        avg_5min_volume_20d=None,
        prediction=0.5,
        account_equity=100_000.0,
    )
    assert result is not None
    assert result.strategy_type == "ORB"


def test_orb_position_sizing(orb):
    """Position size = account_equity * 0.01 / abs(entry - stop)."""
    # Long: entry=high=105, stop=low=95, diff=10
    # position_size = 100_000 * 0.01 / 10 = 100
    candle = _first_candle(open_=100.0, high=105.0, low=95.0, close=106.0, volume=2000.0)
    result = orb.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        first_5min_candle=candle,
        avg_5min_volume_20d=1000.0,
        prediction=0.5,
        account_equity=100_000.0,
    )
    assert result is not None
    expected_size = 100_000.0 * 0.01 / abs(105.0 - 95.0)
    assert abs(result.position_size_usd - expected_size) < 1e-6
