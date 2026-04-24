"""TDD tests for EnsembleModel and MLflowManager — RED phase.

Tests are written against the planned interface. They MUST fail before
implementation exists.
"""
from __future__ import annotations

import os
import shutil
import tempfile

import numpy as np
import pandas as pd
import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_synthetic(n: int = 120) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    """Return (X, y_ma, y_ema) synthetic feature/target data."""
    rng = np.random.default_rng(42)
    X = pd.DataFrame(
        {
            "feat_1": rng.standard_normal(n),
            "feat_2": rng.standard_normal(n),
            "feat_3": rng.standard_normal(n),
        }
    )
    y_ma = pd.Series(rng.standard_normal(n), name="MA_Diff")
    y_ema = pd.Series(rng.standard_normal(n), name="EMA_Diff")
    return X, y_ma, y_ema


# ---------------------------------------------------------------------------
# EnsembleModel tests
# ---------------------------------------------------------------------------

class TestEnsembleModel:
    def test_ensemble_train_predict(self):
        """train() returns metrics dict; predict() returns correct-length array."""
        from apex.models.ensemble import EnsembleModel

        X, y_ma, _ = _make_synthetic()
        model = EnsembleModel()
        metrics = model.train(X, y_ma)

        assert isinstance(metrics, dict), "train() must return a dict"
        assert "r2_walkforward" in metrics, "metrics must include r2_walkforward"
        assert "r2_stacking" in metrics, "metrics must include r2_stacking"
        assert "r2_blending" in metrics, "metrics must include r2_blending"

        preds = model.predict(X)
        assert len(preds) == len(X), "predict() length must match input rows"

    def test_stacking_regressor_structure(self):
        """Base estimator names must be ['rf', 'xgb', 'lgbm', 'ada', 'dt']."""
        from apex.models.ensemble import EnsembleModel

        model = EnsembleModel()
        X, y_ma, _ = _make_synthetic()
        model.train(X, y_ma)

        # Access the internal stacking regressor
        names = [name for name, _ in model._stacking.estimators]
        assert names == ["rf", "xgb", "lgbm", "ada", "dt"], (
            f"Expected ['rf','xgb','lgbm','ada','dt'], got {names}"
        )

    def test_predict_ema_diff_returns_array(self):
        """predict_ema_diff() returns correct-length array after train_ema_diff()."""
        from apex.models.ensemble import EnsembleModel

        X, _, y_ema = _make_synthetic()
        model = EnsembleModel()
        X_main, y_main, _ = _make_synthetic()
        model.train(X_main, y_main)  # train main model first

        model.train_ema_diff(X, y_ema)
        preds = model.predict_ema_diff(X)
        assert len(preds) == len(X), "predict_ema_diff() length must match input rows"

    def test_predict_ema_diff_raises_when_not_trained(self):
        """predict_ema_diff() raises ValueError if _ema_model is None."""
        from apex.models.ensemble import EnsembleModel

        X, y_ma, _ = _make_synthetic()
        model = EnsembleModel()
        model.train(X, y_ma)

        with pytest.raises(ValueError, match="EMA_Diff model not trained"):
            model.predict_ema_diff(X)

    def test_blend_ratio_attribute(self):
        """Constructor stores blend_ratio and target_column."""
        from apex.models.ensemble import EnsembleModel

        m = EnsembleModel(blend_ratio=0.5, target_column="EMA_Diff")
        assert m.blend_ratio == 0.5
        assert m.target_column == "EMA_Diff"


# ---------------------------------------------------------------------------
# MLflowManager tests
# ---------------------------------------------------------------------------

class TestMLflowManager:
    """Each test uses a fresh temp directory so runs don't bleed across tests."""

    @pytest.fixture()
    def tracking_dir(self):
        d = tempfile.mkdtemp()
        yield d
        shutil.rmtree(d, ignore_errors=True)

    @pytest.fixture()
    def trained_model(self):
        from apex.models.ensemble import EnsembleModel

        X, y_ma, _ = _make_synthetic()
        model = EnsembleModel()
        metrics = model.train(X, y_ma)
        return model, metrics

    def test_mlflow_production_tag(self, tracking_dir, trained_model):
        """train_and_register() tags run as production when r2 >= 0 (first run)."""
        from apex.models.mlflow_manager import MLflowManager

        model, metrics = trained_model
        mgr = MLflowManager(tracking_uri=tracking_dir)
        run_id = mgr.train_and_register(
            model=model,
            metrics=metrics,
            blending_weights={"rf": 0.3, "xgb": 0.4, "lgbm": 0.2, "ada": 0.05, "dt": 0.05},
            run_name="test_run",
        )
        assert run_id is not None

        # Search for production run
        import mlflow
        mlflow.set_tracking_uri(tracking_dir)
        client = mlflow.tracking.MlflowClient()
        runs = client.search_runs(
            experiment_ids=["0"],
            filter_string="tags.status = 'production'",
        )
        # May be experiment ID 1 — search all experiments
        from mlflow.entities import ViewType
        runs = client.search_runs(
            experiment_ids=[r.info.experiment_id for r in client.search_runs(
                experiment_ids=["0"],
                filter_string="",
            )] if False else None,
            filter_string="tags.status = 'production'",
            run_view_type=ViewType.ALL,
        ) if False else []

        # Use search_runs with experiment name
        exp = client.get_experiment_by_name("apex_ensemble")
        assert exp is not None, "Experiment 'apex_ensemble' must exist"
        runs = client.search_runs(
            experiment_ids=[exp.experiment_id],
            filter_string="tags.status = 'production'",
        )
        assert len(runs) == 1, f"Expected 1 production run, found {len(runs)}"
        assert runs[0].info.run_id == run_id

    def test_mlflow_r2_promotion_gate_passes(self, tracking_dir, trained_model):
        """New run with r2=0.4 beats existing production r2=0.3 → new run promoted."""
        from apex.models.mlflow_manager import MLflowManager
        import mlflow

        model, _ = trained_model
        mgr = MLflowManager(tracking_uri=tracking_dir)

        # Register first run with r2_walkforward=0.3
        metrics_low = {"r2_walkforward": 0.3, "r2_stacking": 0.2, "r2_blending": 0.25}
        run_id_old = mgr.train_and_register(
            model=model,
            metrics=metrics_low,
            blending_weights={},
            run_name="run_low",
        )

        # Register second run with r2_walkforward=0.4 → should promote
        metrics_high = {"r2_walkforward": 0.4, "r2_stacking": 0.35, "r2_blending": 0.38}
        run_id_new = mgr.train_and_register(
            model=model,
            metrics=metrics_high,
            blending_weights={},
            run_name="run_high",
        )

        mlflow.set_tracking_uri(tracking_dir)
        client = mlflow.tracking.MlflowClient()
        exp = client.get_experiment_by_name("apex_ensemble")
        prod_runs = client.search_runs(
            experiment_ids=[exp.experiment_id],
            filter_string="tags.status = 'production'",
        )
        assert len(prod_runs) == 1, "Exactly 1 production run expected"
        assert prod_runs[0].info.run_id == run_id_new, "New run should be production"

        # Old run should be retired
        old_run = client.get_run(run_id_old)
        assert old_run.data.tags.get("status") == "retired"

    def test_mlflow_r2_promotion_gate_fails(self, tracking_dir, trained_model):
        """New run with r2=0.3 does NOT beat production r2=0.5 → new run retired."""
        from apex.models.mlflow_manager import MLflowManager
        import mlflow

        model, _ = trained_model
        mgr = MLflowManager(tracking_uri=tracking_dir)

        # Register first run with r2=0.5 as production
        metrics_high = {"r2_walkforward": 0.5, "r2_stacking": 0.45, "r2_blending": 0.48}
        run_id_prod = mgr.train_and_register(
            model=model,
            metrics=metrics_high,
            blending_weights={},
            run_name="run_prod",
        )

        # Register second run with r2=0.3 → should NOT promote
        metrics_low = {"r2_walkforward": 0.3, "r2_stacking": 0.25, "r2_blending": 0.28}
        run_id_new = mgr.train_and_register(
            model=model,
            metrics=metrics_low,
            blending_weights={},
            run_name="run_new",
        )

        mlflow.set_tracking_uri(tracking_dir)
        client = mlflow.tracking.MlflowClient()
        exp = client.get_experiment_by_name("apex_ensemble")
        prod_runs = client.search_runs(
            experiment_ids=[exp.experiment_id],
            filter_string="tags.status = 'production'",
        )
        assert len(prod_runs) == 1, "Exactly 1 production run expected"
        assert prod_runs[0].info.run_id == run_id_prod, "Original run should remain production"

        new_run = client.get_run(run_id_new)
        assert new_run.data.tags.get("status") == "retired", "New run should be retired"

    def test_mlflow_no_production_raises(self, tracking_dir):
        """load_production_model() raises RuntimeError on empty tracking dir."""
        from apex.models.mlflow_manager import MLflowManager

        mgr = MLflowManager(tracking_uri=tracking_dir)
        with pytest.raises(RuntimeError, match="No production model found"):
            mgr.load_production_model()

    def test_retire_run(self, tracking_dir, trained_model):
        """retire_run() tags a run status=retired."""
        from apex.models.mlflow_manager import MLflowManager
        import mlflow

        model, metrics = trained_model
        mgr = MLflowManager(tracking_uri=tracking_dir)
        run_id = mgr.train_and_register(
            model=model,
            metrics=metrics,
            blending_weights={},
            run_name="retire_test",
        )

        mgr.retire_run(run_id)

        mlflow.set_tracking_uri(tracking_dir)
        client = mlflow.tracking.MlflowClient()
        run = client.get_run(run_id)
        assert run.data.tags.get("status") == "retired"

        # No production runs should remain
        exp = client.get_experiment_by_name("apex_ensemble")
        prod_runs = client.search_runs(
            experiment_ids=[exp.experiment_id],
            filter_string="tags.status = 'production'",
        )
        assert len(prod_runs) == 0
