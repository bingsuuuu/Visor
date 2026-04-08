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


# --- ICA + Wavelet tests ---
from apex.data.preprocessing import denoise_ica_wavelet, remove_multicollinear_features


def test_denoise_ica_wavelet_returns_same_shape():
    df = _make_df(200)
    result = denoise_ica_wavelet(df, FEATURE_COLS, n_components=5)
    assert result.shape == df.shape
    assert list(result.columns) == list(df.columns)


def test_denoise_ica_wavelet_does_not_modify_input():
    df = _make_df(200)
    original_close = df["close"].copy()
    denoise_ica_wavelet(df, FEATURE_COLS, n_components=5)
    pd.testing.assert_series_equal(df["close"], original_close)


def test_denoise_ica_wavelet_raises_on_insufficient_rows():
    df = _make_df(5)  # way too few rows
    with pytest.raises(ValueError, match="Too few rows"):
        denoise_ica_wavelet(df, FEATURE_COLS, n_components=5)


def test_remove_multicollinear_features_drops_high_vif():
    """Highly correlated features should be dropped."""
    rng = np.random.default_rng(42)
    n = 100
    base = rng.normal(0, 1, n)
    df = pd.DataFrame({
        "a": base,
        "b": base + rng.normal(0, 0.001, n),  # near-perfect collinear with a
        "c": rng.normal(0, 1, n),               # independent
    })
    reduced, dropped = remove_multicollinear_features(df, ["a", "b", "c"], vif_threshold=10.0)
    assert len(dropped) >= 1, "Should have dropped at least one collinear feature"
    assert "a" in reduced.columns or "b" in reduced.columns, "At least one of a/b should survive"


def test_remove_multicollinear_returns_pure_tuple():
    """Output must be (DataFrame, list[str])."""
    df = _make_df(50)
    result = remove_multicollinear_features(df, FEATURE_COLS, vif_threshold=10.0)
    assert isinstance(result, tuple)
    assert len(result) == 2
    reduced_df, dropped_cols = result
    assert isinstance(reduced_df, pd.DataFrame)
    assert isinstance(dropped_cols, list)


def test_remove_multicollinear_does_not_modify_input():
    df = _make_df(50)
    original_cols = list(df.columns)
    remove_multicollinear_features(df, FEATURE_COLS)
    assert list(df.columns) == original_cols
