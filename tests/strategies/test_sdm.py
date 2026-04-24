"""TDD tests for SentimentDrivenMomentum strategy (STR-03).

RED phase — all tests must fail before implementation.
"""
import pytest
from datetime import datetime, timedelta
from apex.strategies.sdm import SentimentDrivenMomentum
from apex.strategies.base import StrategySignal

SOURCES = ["alpaca_news", "finnhub_social", "stocktwits", "reddit", "grok"]


@pytest.fixture
def sdm():
    return SentimentDrivenMomentum()


def _all_bullish(n: int = 5) -> dict:
    """Return dict of n bullish sources (positive scores)."""
    return {src: 0.8 for src in SOURCES[:n]}


def _all_bearish(n: int = 5) -> dict:
    """Return dict of n bearish sources (negative scores)."""
    return {src: -0.8 for src in SOURCES[:n]}


def test_sdm_regime_gate_range_bound(sdm):
    """Range-Bound regime → returns None."""
    scores = _all_bullish(5)
    result = sdm.evaluate(
        ticker="AAPL",
        regime="Range-Bound",
        sentiment_scores=scores,
        prediction=0.5,
        account_equity=100_000.0,
        entry_price=150.0,
    )
    assert result is None


def test_sdm_regime_gate_macro_shock(sdm):
    """Macro-Shock regime → returns None."""
    scores = _all_bullish(5)
    result = sdm.evaluate(
        ticker="AAPL",
        regime="Macro-Shock",
        sentiment_scores=scores,
        prediction=0.5,
        account_equity=100_000.0,
        entry_price=150.0,
    )
    assert result is None


def test_sdm_4of5_consensus(sdm):
    """4 of 5 sources agree bullish → StrategySignal with strategy_type='SDM'."""
    # 4 bullish, 1 bearish
    scores = {
        "alpaca_news": 0.8,
        "finnhub_social": 0.7,
        "stocktwits": 0.9,
        "reddit": 0.6,
        "grok": -0.5,  # 1 disagrees
    }
    result = sdm.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        sentiment_scores=scores,
        prediction=0.5,
        account_equity=100_000.0,
        entry_price=150.0,
    )
    assert result is not None
    assert isinstance(result, StrategySignal)
    assert result.strategy_type == "SDM"
    assert result.ticker == "AAPL"
    assert result.da_penalty == 0.0


def test_sdm_5of5_consensus(sdm):
    """5 of 5 sources agree bullish → StrategySignal, da_penalty=0.0."""
    result = sdm.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        sentiment_scores=_all_bullish(5),
        prediction=0.5,
        account_equity=100_000.0,
        entry_price=150.0,
    )
    assert result is not None
    assert result.da_penalty == 0.0


def test_sdm_degraded_gate_3_sources_majority(sdm):
    """3 sources valid (2 bullish, 1 bearish) → StrategySignal with da_penalty=0.10."""
    # Only 3 sources present; 2 bullish majority
    scores = {
        "alpaca_news": 0.8,
        "finnhub_social": 0.7,
        "stocktwits": -0.5,
        # reddit and grok absent (None → invalid, missing from dict counts as invalid)
    }
    result = sdm.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        sentiment_scores=scores,
        prediction=0.5,
        account_equity=100_000.0,
        entry_price=150.0,
    )
    assert result is not None
    assert result.strategy_type == "SDM"
    assert abs(result.da_penalty - 0.10) < 1e-9


def test_sdm_degraded_gate_4_sources(sdm):
    """4 sources valid (3 bullish, 1 bearish) → fires with da_penalty=0.10."""
    scores = {
        "alpaca_news": 0.8,
        "finnhub_social": 0.7,
        "stocktwits": 0.6,
        "reddit": -0.5,
        # grok absent
    }
    result = sdm.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        sentiment_scores=scores,
        prediction=0.5,
        account_equity=100_000.0,
        entry_price=150.0,
    )
    assert result is not None
    assert abs(result.da_penalty - 0.10) < 1e-9


def test_sdm_insufficient_sources(sdm):
    """Only 2 sources valid → returns None."""
    scores = {
        "alpaca_news": 0.8,
        "finnhub_social": 0.7,
        # remaining 3 absent from dict
    }
    result = sdm.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        sentiment_scores=scores,
        prediction=0.5,
        account_equity=100_000.0,
        entry_price=150.0,
    )
    assert result is None


def test_sdm_full_gate_3_of_5_agree_fires_not_degraded(sdm):
    """5 sources present but only 3 agree bullish (2 bearish) — below 4-of-5 threshold → None (not degraded, all 5 valid)."""
    scores = {
        "alpaca_news": 0.8,
        "finnhub_social": 0.7,
        "stocktwits": 0.6,
        "reddit": -0.5,
        "grok": -0.4,
    }
    result = sdm.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        sentiment_scores=scores,
        prediction=0.5,
        account_equity=100_000.0,
        entry_price=150.0,
    )
    assert result is None


def test_sdm_hard_kill_dt(sdm):
    """get_hard_kill_dt(ts) → ts + 108 minutes exactly."""
    ts = datetime(2024, 1, 15, 9, 30, 0)
    kill_dt = sdm.get_hard_kill_dt(ts)
    expected = ts + timedelta(minutes=108)
    assert kill_dt == expected


def test_sdm_none_value_in_dict_counts_as_invalid(sdm):
    """Explicit None score in dict counts as invalid (not as 0.0)."""
    # 4 bullish + 1 None = 4 valid sources → degraded gate (da_penalty=0.10)
    scores = {
        "alpaca_news": 0.8,
        "finnhub_social": 0.7,
        "stocktwits": 0.9,
        "reddit": 0.6,
        "grok": None,   # explicit None = invalid
    }
    result = sdm.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        sentiment_scores=scores,
        prediction=0.5,
        account_equity=100_000.0,
        entry_price=150.0,
    )
    assert result is not None
    # 4 valid sources → degraded gate fires
    assert abs(result.da_penalty - 0.10) < 1e-9


def test_sdm_zero_score_counts_as_valid_neutral(sdm):
    """Score of 0.0 is valid but neutral (neither bullish nor bearish vote)."""
    # 4 bullish + 1 exactly 0.0 — 0.0 is valid but neutral direction
    # 5 sources valid, 4 bullish, 1 neutral — 4+ agree bullish → fires with da_penalty=0.0
    scores = {
        "alpaca_news": 0.8,
        "finnhub_social": 0.7,
        "stocktwits": 0.9,
        "reddit": 0.6,
        "grok": 0.0,  # neutral
    }
    result = sdm.evaluate(
        ticker="AAPL",
        regime="Trending-Bullish",
        sentiment_scores=scores,
        prediction=0.5,
        account_equity=100_000.0,
        entry_price=150.0,
    )
    # 5 valid sources; 4 bullish votes → meets 4-of-5 full gate → da_penalty=0.0
    assert result is not None
    assert result.da_penalty == 0.0
