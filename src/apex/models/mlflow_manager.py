"""MLflow file-based tracking manager for APEX ensemble models.

Handles:
  - train_and_register(): log metrics, blending weights, R² promotion gate
  - load_production_model(): load production-tagged run or raise
  - retire_run(): tag a run as retired (rollback mechanic)
  - check_rollback_needed(): flag stale accuracy for caller-driven rollback
  - _get_production_r2(): internal helper for R² promotion gate

Promotion gate: new run is tagged production ONLY if its r2_walkforward >=
current production run's r2_walkforward. Otherwise new run is immediately
tagged retired and a warning is logged.

MLflow filter strings use single-quoted values:
    "tags.status = 'production'"   <- correct (double quotes rejected by MLflow)

Windows note: bare Windows paths (C:\\...) have URI scheme 'c' which MLflow
rejects. _normalise_uri() converts any bare path to a file:/// URI.
"""
from __future__ import annotations

import json
import logging
import tempfile
from pathlib import Path

import mlflow
import mlflow.sklearn
from mlflow.entities import ViewType
from mlflow.tracking import MlflowClient

from apex.models.ensemble import EnsembleModel

logger = logging.getLogger(__name__)


class MLflowManager:
    """Wraps file-based MLflow tracking with production tag lifecycle.

    Parameters
    ----------
    tracking_uri:
        Absolute path to the MLflow tracking directory (data/mlruns/).
        Use settings.mlflow_tracking_uri from config.py.
        Bare paths are automatically normalised to file:/// URIs.
    experiment_name:
        MLflow experiment name. Defaults to "apex_ensemble".
    """

    def __init__(
        self,
        tracking_uri: str,
        experiment_name: str = "apex_ensemble",
    ) -> None:
        # Normalise to file:/// URI so MLflow accepts bare Windows/Unix paths
        normalised_uri = self._normalise_uri(tracking_uri)
        self.tracking_uri = normalised_uri
        self.experiment_name = experiment_name

        # Set tracking URI before any MLflow API call
        mlflow.set_tracking_uri(normalised_uri)
        mlflow.set_experiment(experiment_name)

        self._client = MlflowClient(tracking_uri=normalised_uri)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def train_and_register(
        self,
        model: EnsembleModel,
        metrics: dict,
        blending_weights: dict,
        run_name: str,
    ) -> str:
        """Log model, metrics, and blending weights; apply R² promotion gate.

        Parameters
        ----------
        model:
            Trained EnsembleModel instance.
        metrics:
            Dict containing at least "r2_walkforward" (and optionally
            "r2_stacking", "r2_blending").
        blending_weights:
            Per-model weight dict to persist as blending_weights.json artifact.
        run_name:
            Human-readable name for this MLflow run.

        Returns
        -------
        run_id: str
        """
        mlflow.set_tracking_uri(self.tracking_uri)
        mlflow.set_experiment(self.experiment_name)

        with mlflow.start_run(run_name=run_name) as run:
            run_id = run.info.run_id

            # Log all scalar metrics
            for key, value in metrics.items():
                if isinstance(value, (int, float)):
                    mlflow.log_metric(key, float(value))

            # Log blending weights as JSON artifact
            with tempfile.TemporaryDirectory() as tmp_dir:
                weights_path = Path(tmp_dir) / "blending_weights.json"
                weights_path.write_text(json.dumps(blending_weights))
                mlflow.log_artifact(str(weights_path))

            # Log model
            mlflow.sklearn.log_model(model, artifact_path="model")

        # R² promotion gate (outside the run context — tags are set after close)
        new_r2 = float(metrics.get("r2_walkforward", 0.0))
        current_r2 = self._get_production_r2()

        if new_r2 >= current_r2:
            # Retire existing production run (if any) before promoting new one
            self._retire_current_production()
            self._client.set_tag(run_id, "status", "production")
            logger.info(
                "New model (r2=%.4f) promoted to production (previous r2=%.4f).",
                new_r2,
                current_r2,
            )
        else:
            self._client.set_tag(run_id, "status", "retired")
            logger.warning(
                "New model (r2=%.4f) did not beat current production (r2=%.4f); "
                "keeping existing production model.",
                new_r2,
                current_r2,
            )

        return run_id

    def load_production_model(self) -> tuple[EnsembleModel, str]:
        """Load the production-tagged model.

        Returns
        -------
        (model, run_id)

        Raises
        ------
        RuntimeError
            If no run is tagged status=production.
        """
        mlflow.set_tracking_uri(self.tracking_uri)
        exp = self._client.get_experiment_by_name(self.experiment_name)
        if exp is None:
            raise RuntimeError(
                "No production model found. Run --train first."
            )

        runs = self._client.search_runs(
            experiment_ids=[exp.experiment_id],
            filter_string="tags.status = 'production'",
            run_view_type=ViewType.ACTIVE_ONLY,
        )
        if not runs:
            raise RuntimeError(
                "No production model found. Run --train first."
            )

        run = runs[0]
        run_id = run.info.run_id
        model_uri = f"runs:/{run_id}/model"
        model = mlflow.sklearn.load_model(model_uri)
        return model, run_id

    def retire_run(self, run_id: str) -> None:
        """Tag a run as retired (rollback mechanic).

        Parameters
        ----------
        run_id:
            MLflow run ID to retire.
        """
        mlflow.set_tracking_uri(self.tracking_uri)
        self._client.set_tag(run_id, "status", "retired")

    def check_rollback_needed(self, _run_id: str, accuracy_21d: float) -> bool:
        """Return True if 21-day rolling accuracy falls below 50%.

        Caller handles rollback via retire_run() + promoting previous run.

        Parameters
        ----------
        _run_id:
            Run ID to evaluate (reserved for future per-run thresholds).
        accuracy_21d:
            21-day rolling directional accuracy (fraction, e.g. 0.48).
        """
        return accuracy_21d < 0.50

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_production_r2(self) -> float:
        """Return r2_walkforward of the current production run.

        Returns 0.0 if no production run exists or metric is missing
        (first training — any new run beats the baseline).
        """
        mlflow.set_tracking_uri(self.tracking_uri)
        exp = self._client.get_experiment_by_name(self.experiment_name)
        if exp is None:
            return 0.0

        runs = self._client.search_runs(
            experiment_ids=[exp.experiment_id],
            filter_string="tags.status = 'production'",
            run_view_type=ViewType.ACTIVE_ONLY,
        )
        if not runs:
            return 0.0

        run_id = runs[0].info.run_id
        try:
            history = self._client.get_metric_history(run_id, "r2_walkforward")
            if history:
                return float(history[-1].value)
        except Exception:
            pass
        return 0.0

    def _retire_current_production(self) -> None:
        """Find the current production run and tag it retired.

        Called before promoting a new run to avoid two concurrent
        production-tagged runs.
        """
        mlflow.set_tracking_uri(self.tracking_uri)
        exp = self._client.get_experiment_by_name(self.experiment_name)
        if exp is None:
            return

        runs = self._client.search_runs(
            experiment_ids=[exp.experiment_id],
            filter_string="tags.status = 'production'",
            run_view_type=ViewType.ACTIVE_ONLY,
        )
        for run in runs:
            self._client.set_tag(run.info.run_id, "status", "retired")

    @staticmethod
    def _normalise_uri(uri: str) -> str:
        """Convert a bare filesystem path to a file:/// URI for MLflow.

        MLflow's URI scheme detector splits on ':' — bare Windows paths
        like 'C:\\Users\\...' produce scheme 'c', which MLflow rejects.
        Paths that already start with 'file://' or a recognised scheme
        ('http', 'https', 'sqlite', etc.) are returned unchanged.
        """
        recognised_schemes = {
            "file", "http", "https", "sqlite", "postgresql",
            "mysql", "mssql", "databricks", "databricks-uc", "uc",
        }
        # Check if already a valid URI scheme (scheme has no backslashes)
        if "://" in uri:
            scheme = uri.split("://")[0].lower()
            if scheme in recognised_schemes:
                return uri

        # Treat as a filesystem path — convert to file:/// URI
        return Path(uri).as_uri()
