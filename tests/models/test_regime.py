"""Tests for RegimeClassifier — Phase 3 Plan 01."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from apex.models.regime import RegimeClassifier


@pytest.fixture
def clf():
    return RegimeClassifier()


def _make_close(n: int = 300, slope: float = 0.0) -> pd.Series:
    """Generate a synthetic close price series of length n with optional linear slope."""
    rng = np.random.default_rng(42)
    noise = rng.normal(0, 0.5, n)
    base = 100.0 + slope * np.arange(n)
    return pd.Series(base + noise)


def _make_atr(n: int = 300, scale: float = 1.0) -> pd.Series:
    """Generate a constant ATR series for controlled test cases."""
    return pd.Series(np.full(n, scale))


# ---------- constant tests ----------

def test_constants():
    assert RegimeClassifier.MACRO_SHOCK == "Macro-Shock"
    assert RegimeClassifier.HIGH_VOL == "High-Volatility"
    assert RegimeClassifier.TRENDING_BULLISH == "Trending-Bullish"
    assert RegimeClassifier.TRENDING_BEARISH == "Trending-Bearish"
    assert RegimeClassifier.RANGE_BOUND == "Range-Bound"


# ---------- Priority 1: Macro-Shock (VIX > 35) ----------

def test_macro_shock_fires_on_high_vix(clf):
    close = _make_close()
    atr = _make_atr()
    result = clf.classify(vix_close=40.0, close_series=close, atr_series=atr)
    assert result == RegimeClassifier.MACRO_SHOCK


def test_macro_shock_exact_boundary_above(clf):
    """VIX = 35.01 → Macro-Shock."""
    close = _make_close()
    atr = _make_atr()
    result = clf.classify(vix_close=35.01, close_series=close, atr_series=atr)
    assert result == RegimeClassifier.MACRO_SHOCK


def test_macro_shock_boundary_at_35_is_not_triggered(clf):
    """VIX = 35.0 exactly → NOT Macro-Shock (strictly > 35)."""
    close = _make_close()
    atr = _make_atr(scale=0.5)  # low ATR, low VIX → Range-Bound or other
    result = clf.classify(vix_close=35.0, close_series=close, atr_series=atr)
    assert result != RegimeClassifier.MACRO_SHOCK


# ---------- Priority 2: High-Volatility (ATR > 80th pct of 252d window) ----------

def test_high_volatility_fires_when_latest_atr_high(clf):
    """Last ATR value well above 80th percentile → High-Volatility."""
    # 252 values of 1.0, then a spike to 10.0 at the end
    atr_vals = np.full(252, 1.0)
    atr_vals[-1] = 10.0
    atr = pd.Series(atr_vals)
    close = _make_close()
    result = clf.classify(vix_close=20.0, close_series=close, atr_series=atr)
    assert result == RegimeClassifier.HIGH_VOL


def test_high_volatility_not_triggered_when_atr_normal(clf):
    """Uniform ATR — latest is not above 80th percentile → not High-Vol."""
    atr = _make_atr(n=252, scale=1.0)  # all values equal; last == mean == p80
    close = _make_close()
    result = clf.classify(vix_close=20.0, close_series=close, atr_series=atr)
    assert result != RegimeClassifier.HIGH_VOL


# ---------- Priority 1 wins over Priority 2 ----------

def test_macro_shock_overrides_high_vol(clf):
    """VIX=40 AND high ATR → still Macro-Shock, not High-Volatility."""
    atr_vals = np.full(252, 1.0)
    atr_vals[-1] = 10.0
    atr = pd.Series(atr_vals)
    close = _make_close()
    result = clf.classify(vix_close=40.0, close_series=close, atr_series=atr)
    assert result == RegimeClassifier.MACRO_SHOCK


# ---------- Priority 3: Trending-Bullish / Trending-Bearish ----------

def test_trending_bullish_with_strong_uptrend(clf):
    """Strong upward trend in last 31 days → autocorrelation detected → Trending-Bullish."""
    # Use a highly autocorrelated uptrend: each day = prev + constant
    n = 300
    prices = pd.Series(np.linspace(100, 200, n))  # linear uptrend
    atr = _make_atr(n=n, scale=0.5)
    result = clf.classify(vix_close=18.0, close_series=prices, atr_series=atr)
    assert result == RegimeClassifier.TRENDING_BULLISH


def test_trending_bearish_with_strong_downtrend(clf):
    """Strong downward trend in last 31 days → autocorrelation detected → Trending-Bearish."""
    n = 300
    prices = pd.Series(np.linspace(200, 100, n))  # linear downtrend
    atr = _make_atr(n=n, scale=0.5)
    result = clf.classify(vix_close=18.0, close_series=prices, atr_series=atr)
    assert result == RegimeClassifier.TRENDING_BEARISH


# ---------- Priority 4: Range-Bound ----------

def test_range_bound_is_fallback(clf):
    """White noise prices, low VIX, normal ATR → Range-Bound."""
    rng = np.random.default_rng(0)
    # i.i.d. returns → no autocorrelation
    prices = pd.Series(100 + np.cumsum(rng.normal(0, 0.01, 300)))
    # Keep it low vol so no High-Vol trigger; use random walk which typically has no 1-lag autocorrelation
    atr = _make_atr(n=300, scale=0.5)
    # We'll use a deterministic flat series for the range-bound case to guarantee no autocorrelation in RETURNS
    flat_prices = pd.Series(np.full(300, 100.0))
    result = clf.classify(vix_close=15.0, close_series=flat_prices, atr_series=atr)
    assert result == RegimeClassifier.RANGE_BOUND


# ---------- compute_atr static method ----------

def test_compute_atr_returns_series(clf):
    n = 100
    df = pd.DataFrame({
        "high": np.full(n, 105.0),
        "low": np.full(n, 95.0),
        "close": np.full(n, 100.0),
    })
    atr = RegimeClassifier.compute_atr(df, window=20)
    assert isinstance(atr, pd.Series)
    assert len(atr) == n
    # After warmup, ATR for constant OHLCV should be ~10 (H-L = 10, prev_C same)
    assert abs(atr.dropna().iloc[-1] - 10.0) < 1e-6
