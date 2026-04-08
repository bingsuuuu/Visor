"""Tests for walk-forward backtesting harness."""
import numpy as np
import pandas as pd
import pytest
from apex.backtest import (
    walk_forward_windows, run_backtest, aggregate_results, COMMISSION
)


def _make_price_df(n: int) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    return pd.DataFrame({
        "close": 100 + np.cumsum(rng.normal(0, 1, n)),
        "volume": rng.integers(500_000, 2_000_000, n),
    })


def test_walk_forward_exact_window_sizes():
    df = _make_price_df(600)
    windows = walk_forward_windows(df, train_days=252, test_days=63, step_days=21)
    for train, test in windows:
        assert len(train) == 252
        assert len(test) == 63


def test_walk_forward_minimum_4_periods():
    df = _make_price_df(600)
    windows = walk_forward_windows(df)
    assert len(windows) >= 4


def test_walk_forward_raises_on_insufficient_data():
    df = _make_price_df(300)  # too small for 4 windows
    with pytest.raises(AssertionError, match="Insufficient data"):
        walk_forward_windows(df)


def test_walk_forward_non_expanding_windows():
    """Each training window starts step_days later than the previous — not expanding."""
    df = _make_price_df(600)
    windows = walk_forward_windows(df, train_days=252, test_days=63, step_days=21)
    if len(windows) >= 2:
        train1, _ = windows[0]
        train2, _ = windows[1]
        assert len(train1) == len(train2) == 252  # same size, not expanding


def test_commission_deducted_from_aggregate():
    returns = [0.05, 0.03, -0.01, 0.04]
    result = aggregate_results(returns)
    expected_net = [r - COMMISSION for r in returns]
    assert abs(result["mean_return"] - np.mean(expected_net)) < 1e-9
    assert result["commission_per_period"] == COMMISSION


def test_aggregate_results_n_periods():
    returns = [0.01, 0.02, 0.03, 0.04]
    result = aggregate_results(returns)
    assert result["n_periods"] == 4


def test_run_backtest_calls_strategy_per_window():
    df = _make_price_df(600)
    windows = walk_forward_windows(df)
    call_count = [0]

    def fake_strategy(train, test):
        call_count[0] += 1
        return 0.01

    results = run_backtest(windows, fake_strategy)
    assert call_count[0] == len(windows)
    assert len(results) == len(windows)
