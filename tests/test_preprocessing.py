"""Tests for APEX preprocessing pipeline."""
import numpy as np
import pandas as pd
import pytest
from sklearn.preprocessing import StandardScaler
from apex.data.preprocessing import (
    fit_scaler, transform_features, save_scaler, load_scaler,
)

FEATURE_COLS = ["open", "high", "low", "close", "volume"]


def _make_df(n=100):
    rng = np.random.default_rng(42)
    df = pd.DataFrame({
        "open":   rng.normal(150, 10, n),
        "high":   rng.normal(155, 10, n),
        "low":    rng.normal(145, 10, n),
        "close":  rng.normal(152, 10, n),
        "volume": rng.normal(1_000_000, 100_000, n),
    })
    return df


def test_fit_scaler_returns_fitted_scaler():
    df = _make_df()
    scaler = fit_scaler(df, FEATURE_COLS)
    assert isinstance(scaler, StandardScaler)
    assert hasattr(scaler, "mean_")


def test_transform_does_not_modify_input():
    df = _make_df()
    original_close = df["close"].copy()
    scaler = fit_scaler(df, FEATURE_COLS)
    transformed = transform_features(df, scaler, FEATURE_COLS)
    # Original must be unchanged
    pd.testing.assert_series_equal(df["close"], original_close)
    # Transformed must differ
    assert not np.allclose(transformed["close"].values, original_close.values)


def test_transform_produces_zero_mean_unit_variance_on_train_data():
    df = _make_df(200)
    scaler = fit_scaler(df, FEATURE_COLS)
    out = transform_features(df, scaler, FEATURE_COLS)
    for col in FEATURE_COLS:
        assert abs(out[col].mean()) < 1e-8, f"{col} mean not ~0"
        assert abs(out[col].std() - 1.0) < 0.05, f"{col} std not ~1"


def test_save_and_load_scaler_produces_identical_transform(tmp_path):
    df = _make_df()
    scaler = fit_scaler(df, FEATURE_COLS)
    path = tmp_path / "scaler.joblib"
    save_scaler(scaler, path)
    loaded = load_scaler(path)

    test_df = _make_df(10)
    original_out = transform_features(test_df, scaler, FEATURE_COLS)
    loaded_out = transform_features(test_df, loaded, FEATURE_COLS)
    pd.testing.assert_frame_equal(original_out, loaded_out)


def test_transform_uses_transform_not_fit_transform():
    """Inference scaler must use frozen parameters, not refit on new data."""
    train_df = _make_df(100)
    scaler = fit_scaler(train_df, FEATURE_COLS)
    train_mean = scaler.mean_.copy()

    # Apply to completely different distribution — mean_ must not change
    inference_df = _make_df(20)
    inference_df["close"] = inference_df["close"] + 1000  # drastically different
    transform_features(inference_df, scaler, FEATURE_COLS)
    np.testing.assert_array_equal(scaler.mean_, train_mean)
