"""TDD tests for BreakAndRetest strategy (STR-02).

RED phase — all tests must fail before implementation.
"""
import pytest
import numpy as np
import pandas as pd
from apex.strategies.breakretest import BreakAndRetest
from apex.strategies.base import StrategySignal


@pytest.fixture
def br():
    return BreakAndRetest()


def _make_ohlcv_20d(key_level: float = 100.0) -> pd.DataFrame:
    """Create a 20-day OHLCV dataframe with volume concentrated at key_level."""
    np.random.seed(42)
    n = 20
    # Generate prices centered around key_level with most volume at key_level
    prices = np.random.uniform(key_level * 0.95, key_level * 1.05, n)
    # Spike volume at rows where price is near key_level
    volumes = np.ones(n) * 1000.0
    # Row 5, 6, 7 are near key_level with high volume to make it the dominant bucket
    prices[5] = key_level
    prices[6] = key_level + 0.1
    prices[7] = key_level - 0.1
    volumes[5] = 50000.0
    volumes[6] = 50000.0
    volumes[7] = 50000.0

    df = pd.DataFrame({
        "ticker": ["AAPL"] * n,
        "ts": pd.date_range("2024-01-01", periods=n, freq="D"),
        "open": prices - 0.5,
        "high": prices + 1.0,
        "low": prices - 1.0,
        "close": prices,
        "volume": volumes,
    })
    return df


def test_br_regime_gate_macro_shock(br):
    """Macro-Shock regime → returns None."""
    df = _make_ohlcv_20d(key_level=100.0)
    result = br.evaluate(
        ticker="AAPL",
        regime="Macro-Shock",
        ohlcv_20d=df,
        current_price=100.2,
        prediction=0.5,
        account_equity=100_000.0,
    )
    assert result is None


def test_br_regime_gate_range_bound(br):
    """Range-Bound regime → returns None."""
    df = _make_ohlcv_20d(key_level=100.0)
    result = br.evaluate(
        ticker="AAPL",
        regime="Range-Bound",
        ohlcv_20d=df,
        current_price=100.2,
        prediction=0.5,
        account_equity=100_000.0,
    )
    assert result is None


def test_br_fires_high_vol(br):
    """High-Volatility + price at zone + prediction aligned → StrategySignal."""
    df = _make_ohlcv_20d(key_level=100.0)
    # Price within 0.5% of key_level=100; positive prediction = bullish alignment
    result = br.evaluate(
        ticker="AAPL",
        regime="High-Volatility",
        ohlcv_20d=df,
        current_price=100.3,  # within 0.5% of 100.0
        prediction=0.5,
        account_equity=100_000.0,
    )
    assert result is not None
    assert isinstance(result, StrategySignal)
    assert result.strategy_type == "B&R"
    assert result.ticker == "AAPL"
    assert result.regime_state == "High-Volatility"


def test_br_fires_trending_bullish(br):
    """Trending-Bullish + price at zone + positive prediction → StrategySignal."""
    df = _make_ohlcv_20d(key_level=100.0)
    result = br.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        ohlcv_20d=df,
        current_price=100.2,
        prediction=0.3,
        account_equity=100_000.0,
    )
    assert result is not None
    assert result.strategy_type == "B&R"


def test_br_price_too_far_from_zone(br):
    """Price > 0.5% away from key level → returns None."""
    df = _make_ohlcv_20d(key_level=100.0)
    # 102.0 is 2% away from 100.0 — too far
    result = br.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        ohlcv_20d=df,
        current_price=102.0,
        prediction=0.5,
        account_equity=100_000.0,
    )
    assert result is None


def test_br_prediction_misaligned(br):
    """Price at key level but prediction direction misaligned → returns None."""
    df = _make_ohlcv_20d(key_level=100.0)
    # Positive prediction should match bullish; negative is bearish mismatch
    # In Range-Bound, already returns None. Use Trending-Bullish with negative prediction
    result = br.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        ohlcv_20d=df,
        current_price=100.2,
        prediction=-0.5,  # misaligned with Trending-Bullish
        account_equity=100_000.0,
    )
    assert result is None


def test_br_signal_fields(br):
    """Verify stop=1% beyond key level and target=entry+2*(entry-stop)."""
    df = _make_ohlcv_20d(key_level=100.0)
    result = br.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        ohlcv_20d=df,
        current_price=100.2,
        prediction=0.5,
        account_equity=100_000.0,
    )
    assert result is not None
    # stop is 1% below key level for long entry
    key_level = result.entry_price  # entry is key level
    expected_stop = key_level * (1 - 0.01)
    assert abs(result.stop_loss - expected_stop) < 1e-4
    # target = entry + 2*(entry-stop)
    expected_target = key_level + 2 * (key_level - result.stop_loss)
    assert abs(result.target_price - expected_target) < 1e-4
