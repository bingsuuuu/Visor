"""Tests for DTWTransfer — DTW-based transfer weight computation.

TDD RED phase: tests are written before implementation.
MDL-03, MDL-06, MDL-07
"""
from __future__ import annotations

import numpy as np
import pytest


# ---------------------------------------------------------------------------
# compute_dtw_weights tests
# ---------------------------------------------------------------------------


def test_compute_dtw_weights_sums_to_one():
    """Weights for three synthetic source arrays must sum to ~1.0."""
    from apex.models.dtw_transfer import compute_dtw_weights

    rng = np.random.default_rng(42)
    source_closes = {
        "AAPL": rng.standard_normal(63),
        "MSFT": rng.standard_normal(63),
        "GOOG": rng.standard_normal(63),
    }
    target_close = rng.standard_normal(63)

    weights = compute_dtw_weights(source_closes, target_close)

    assert set(weights.keys()) == {"AAPL", "MSFT", "GOOG"}
    assert abs(sum(weights.values()) - 1.0) < 1e-6


def test_dtw_floor_applied():
    """Force one source to be very close to target so raw 1/dist is huge.
    All other weights should still be >= min_weight after flooring."""
    from apex.models.dtw_transfer import compute_dtw_weights

    rng = np.random.default_rng(7)
    target = rng.standard_normal(63)

    # AAPL is almost identical to target — very small distance
    source_closes = {
        "AAPL": target + 1e-10 * rng.standard_normal(63),  # near-identical
        "MSFT": rng.standard_normal(63),                    # unrelated
        "GOOG": rng.standard_normal(63),                    # unrelated
    }

    min_w = 0.05
    weights = compute_dtw_weights(source_closes, target, min_weight=min_w)

    for name, w in weights.items():
        assert w >= min_w - 1e-9, f"{name} weight {w} below floor {min_w}"
    assert abs(sum(weights.values()) - 1.0) < 1e-6


def test_dtw_identical_series_no_error():
    """Target identical to one source must NOT raise ZeroDivisionError."""
    from apex.models.dtw_transfer import compute_dtw_weights

    base = np.linspace(100, 200, 63)
    source_closes = {
        "AAPL": base.copy(),    # identical to target
        "MSFT": base * 0.9,
    }
    target_close = base.copy()

    # Should not raise
    weights = compute_dtw_weights(source_closes, target_close)
    assert abs(sum(weights.values()) - 1.0) < 1e-6


def test_dtw_zscore_normalisation():
    """Two arrays with the same pattern but different price magnitudes should
    produce similar weights — Z-scoring removes magnitude bias."""
    from apex.models.dtw_transfer import compute_dtw_weights

    pattern = np.sin(np.linspace(0, 4 * np.pi, 63))  # same shape

    source_closes = {
        "LOW_MAG": pattern * 1.0,    # ~[-1, 1]
        "HIGH_MAG": pattern * 1000.0,  # ~[-1000, 1000] — same pattern, bigger scale
    }
    target_close = pattern * 5.0  # also same pattern

    weights = compute_dtw_weights(source_closes, target_close)

    # Both sources have essentially the same pattern after Z-scoring,
    # so their weights should be close to equal (within 10pp).
    diff = abs(weights["LOW_MAG"] - weights["HIGH_MAG"])
    assert diff < 0.10, (
        f"Expected similar weights for same-pattern sources, got {weights}"
    )


# ---------------------------------------------------------------------------
# check_retraining_triggers tests (DTWTransfer class)
# ---------------------------------------------------------------------------


def _make_repo_with_signal_log(regime_rows: list[str], vix_rows: list[float] | None = None):
    """Create an in-memory ApexRepository with pre-populated signal_log and
    optionally internal_factors (for VIX history)."""
    import uuid
    from datetime import datetime, timedelta, timezone
    from apex.data.repository import ApexRepository

    repo = ApexRepository(":memory:")

    # Insert signal_log rows with given regime_states (most recent last → order matters)
    for i, regime in enumerate(regime_rows):
        ts = datetime(2024, 1, 1, tzinfo=timezone.utc) + timedelta(days=i)
        repo.upsert_signal_log({
            "signal_id": str(uuid.uuid4()),
            "ticker": "TSLA",
            "ts": ts,
            "signal_type": "BUY",
            "regime_state": regime,
            "confidence": 0.7,
            "predicted_ma_diff": 0.5,
            "raw_score": 0.5,
            "position_size_pct": 0.05,
            "tp_price": 200.0,
            "sl_price": 180.0,
            "expiry_ts": ts + timedelta(hours=24),
        })

    if vix_rows:
        import pandas as pd
        base_ts = datetime(2024, 1, 1, tzinfo=timezone.utc)
        df = pd.DataFrame([
            {
                "ticker": "^VIX",
                "ts": base_ts + timedelta(days=i),
                "open": v,
                "high": v,
                "low": v,
                "close": v,
                "volume": 0,
            }
            for i, v in enumerate(vix_rows)
        ])
        repo.upsert_ohlcv(df)

    return repo


def test_retraining_trigger_accuracy():
    """accuracy_21d below 0.50 must return True."""
    from apex.models.dtw_transfer import DTWTransfer

    repo = _make_repo_with_signal_log(["Range-Bound"] * 5)
    dt = DTWTransfer(repo=repo, config={})

    result = dt.check_retraining_triggers(
        repo=repo,
        current_vix=15.0,
        current_regime="Range-Bound",
        accuracy_21d=0.48,
    )
    assert result is True


def test_retraining_trigger_no_trigger():
    """All conditions False → returns False."""
    from apex.models.dtw_transfer import DTWTransfer

    repo = _make_repo_with_signal_log(["Range-Bound"] * 5)
    dt = DTWTransfer(repo=repo, config={})

    result = dt.check_retraining_triggers(
        repo=repo,
        current_vix=18.0,
        current_regime="Range-Bound",
        accuracy_21d=0.65,
    )
    assert result is False


def test_retraining_trigger_vix():
    """VIX > 30 for 3 consecutive sessions → returns True."""
    from apex.models.dtw_transfer import DTWTransfer

    # Insert 3 VIX values all > 30
    repo = _make_repo_with_signal_log(
        ["Range-Bound"] * 5,
        vix_rows=[32.0, 31.5, 33.0],
    )
    dt = DTWTransfer(repo=repo, config={})

    result = dt.check_retraining_triggers(
        repo=repo,
        current_vix=33.0,
        current_regime="Range-Bound",
        accuracy_21d=0.60,
    )
    assert result is True


def test_retraining_trigger_regime_shift():
    """Last 5 signal_log rows all have same non-Range-Bound regime differing
    from current_regime → returns True."""
    from apex.models.dtw_transfer import DTWTransfer

    # 5 rows all "Trending-Bullish", current is "Range-Bound"
    repo = _make_repo_with_signal_log(["Trending-Bullish"] * 5)
    dt = DTWTransfer(repo=repo, config={})

    result = dt.check_retraining_triggers(
        repo=repo,
        current_vix=15.0,
        current_regime="Range-Bound",
        accuracy_21d=0.60,
    )
    assert result is True
