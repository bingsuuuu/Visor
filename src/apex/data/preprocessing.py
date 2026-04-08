"""Preprocessing pipeline for APEX. INF-05, INF-06, INF-07.

Design rules:
- Scaler is fit on training window ONLY and persisted via joblib
- ICA + Wavelet denoising is batch-only (training data, never at inference)
- VIF analysis iteratively drops features until all VIF < 10
- All functions are pure: input DataFrame in, output DataFrame out, no side effects
"""
from __future__ import annotations

import structlog
from pathlib import Path
from typing import Sequence

import joblib
import numpy as np
import pandas as pd
import pywt
from sklearn.decomposition import FastICA
from sklearn.preprocessing import StandardScaler
from statsmodels.stats.outliers_influence import variance_inflation_factor

log = structlog.get_logger()


# ---------------------------------------------------------------------------
# Z-score normalisation (INF-05)
# ---------------------------------------------------------------------------

def fit_scaler(
    train_df: pd.DataFrame,
    feature_cols: Sequence[str],
) -> StandardScaler:
    """Fit StandardScaler on training data. Returns fitted scaler. Never call at inference."""
    scaler = StandardScaler()
    scaler.fit(train_df[list(feature_cols)])
    log.info("scaler_fitted", n_features=len(feature_cols), n_samples=len(train_df))
    return scaler


def transform_features(
    df: pd.DataFrame,
    scaler: StandardScaler,
    feature_cols: Sequence[str],
) -> pd.DataFrame:
    """Apply fitted scaler.transform() to df. Returns new DataFrame — input unchanged."""
    out = df.copy()
    out[list(feature_cols)] = scaler.transform(df[list(feature_cols)])
    return out


def save_scaler(scaler: StandardScaler, path: str | Path) -> None:
    """Persist fitted scaler to disk via joblib."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(scaler, p)
    log.info("scaler_saved", path=str(p))


def load_scaler(path: str | Path) -> StandardScaler:
    """Load persisted scaler from disk."""
    scaler = joblib.load(Path(path))
    log.info("scaler_loaded", path=str(path))
    return scaler


# ---------------------------------------------------------------------------
# ICA + Wavelet denoising (INF-06) — batch preprocessing on training data ONLY
# ---------------------------------------------------------------------------

def denoise_ica_wavelet(
    df: pd.DataFrame,
    feature_cols: Sequence[str],
    n_components: int | None = None,
    wavelet: str = "db4",
    level: int = 1,
) -> pd.DataFrame:
    """
    Apply FastICA + PyWavelets wavelet denoising to training data.
    NEVER call at inference time — batch preprocessing only.

    Raises ValueError if too few rows for ICA.
    """
    n_comp = n_components or len(feature_cols)
    if len(df) < 2 * n_comp:
        raise ValueError(
            f"Too few rows ({len(df)}) for ICA with {n_comp} components. "
            f"Need at least {2 * n_comp} rows."
        )

    X = df[list(feature_cols)].values.astype(float)

    # Step 1: ICA — decompose into independent components
    ica = FastICA(n_components=n_comp, random_state=42, max_iter=1000)
    components = ica.fit_transform(X)

    # Step 2: Wavelet denoising on each component
    denoised_components = np.zeros_like(components)
    for i in range(components.shape[1]):
        coeffs = pywt.wavedec(components[:, i], wavelet, level=level)
        # Soft threshold using median absolute deviation
        sigma = np.median(np.abs(coeffs[-1])) / 0.6745
        threshold = sigma * np.sqrt(2 * np.log(len(components[:, i])))
        denoised_coeffs = [pywt.threshold(c, threshold, mode="soft") for c in coeffs]
        denoised_components[:, i] = pywt.waverec(denoised_coeffs, wavelet)[: len(components)]

    # Step 3: Reconstruct features from denoised components
    reconstructed = ica.inverse_transform(denoised_components)
    out = df.copy()
    out[list(feature_cols)] = reconstructed
    log.info("ica_wavelet_denoised", n_features=len(feature_cols), n_rows=len(df))
    return out


# ---------------------------------------------------------------------------
# VIF feature selection (INF-07)
# ---------------------------------------------------------------------------

def remove_multicollinear_features(
    df: pd.DataFrame,
    feature_cols: Sequence[str],
    vif_threshold: float = 10.0,
) -> tuple[pd.DataFrame, list[str]]:
    """
    Iteratively drop the highest-VIF feature until all remaining features have VIF < threshold.
    Returns (reduced_df, list_of_dropped_columns).

    Uses statsmodels variance_inflation_factor — not hand-rolled.
    """
    remaining_cols = list(feature_cols)
    dropped = []

    while len(remaining_cols) > 1:
        X = df[remaining_cols].values.astype(float)
        vifs = [
            variance_inflation_factor(X, i)
            for i in range(X.shape[1])
        ]
        max_vif = max(vifs)
        if max_vif < vif_threshold:
            break
        worst_idx = vifs.index(max_vif)
        worst_col = remaining_cols[worst_idx]
        remaining_cols.pop(worst_idx)
        dropped.append(worst_col)
        log.info("vif_dropped_feature", feature=worst_col, vif=max_vif)

    log.info("vif_complete", retained=len(remaining_cols), dropped=len(dropped))
    return df[remaining_cols].copy(), dropped
