"""Walk-forward backtesting harness for APEX. INF-08.

Uses a fixed-window rolling walk-forward:
  - 252-day training window (never expanding)
  - 63-day test window
  - 21-day step size
  - Minimum 4 test periods enforced
  - 0.025% commission baked into all return calculations
"""
from __future__ import annotations
import structlog
from typing import Callable

import numpy as np
import pandas as pd

log = structlog.get_logger()

COMMISSION: float = 0.00025  # 0.025% per trade


def walk_forward_windows(
    df: pd.DataFrame,
    train_days: int = 252,
    test_days: int = 63,
    step_days: int = 21,
) -> list[tuple[pd.DataFrame, pd.DataFrame]]:
    """
    Generate (train, test) DataFrame pairs for walk-forward validation.

    Fixed-window: each train window is exactly train_days rows.
    DO NOT use sklearn TimeSeriesSplit (expanding window).
    """
    n = len(df)
    windows = []
    start = 0
    while start + train_days + test_days <= n:
        train = df.iloc[start:start + train_days].copy()
        test = df.iloc[start + train_days:start + train_days + test_days].copy()
        windows.append((train, test))
        start += step_days

    assert len(windows) >= 4, (
        f"Insufficient data for walk-forward: need >= 4 test periods, got {len(windows)}. "
        f"DataFrame has {n} rows; need at least {train_days + test_days + 3 * step_days} rows."
    )
    log.info("walk_forward_windows_generated", n_windows=len(windows))
    return windows


def run_backtest(
    windows: list[tuple[pd.DataFrame, pd.DataFrame]],
    strategy_fn: Callable[[pd.DataFrame, pd.DataFrame], float],
) -> list[float]:
    """
    Run strategy_fn(train_df, test_df) for each window.
    Returns list of raw period returns (commission not yet applied).
    strategy_fn must return a float (period return as decimal, e.g. 0.05 = 5%).
    """
    results = []
    for i, (train, test) in enumerate(windows):
        try:
            period_return = strategy_fn(train, test)
            results.append(float(period_return))
            log.info("backtest_period_complete", period=i + 1, raw_return=period_return)
        except Exception as exc:
            log.error("backtest_period_failed", period=i + 1, error=str(exc))
            results.append(0.0)
    return results


def aggregate_results(window_returns: list[float]) -> dict:
    """
    Compute aggregate performance metrics across all walk-forward windows.
    Commission (0.025%) is deducted from each period return.
    """
    if not window_returns:
        return {"n_periods": 0, "mean_return": 0.0, "mean_sharpe": 0.0, "total_return": 0.0}

    net_returns = np.array(window_returns) - COMMISSION
    n = len(net_returns)
    mean_return = float(np.mean(net_returns))
    std_return = float(np.std(net_returns))
    sharpe = float(mean_return / std_return * np.sqrt(252 / 63)) if std_return > 0 else 0.0
    total_return = float(np.prod(1 + net_returns) - 1)

    result = {
        "n_periods": n,
        "mean_return": round(mean_return, 6),
        "std_return": round(std_return, 6),
        "mean_sharpe": round(sharpe, 4),
        "total_return": round(total_return, 6),
        "commission_per_period": COMMISSION,
    }
    log.info("backtest_aggregate", **result)
    return result
