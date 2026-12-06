"""What the dispatch app calls for each new delivery."""
from functools import lru_cache

import mlflow
import pandas as pd
from mlflow import MlflowClient

from features import build_features, lookup_driver_rates
from settings import MODEL_NAME


@lru_cache
def load():
    client = MlflowClient()
    mv = client.get_model_version_by_alias(MODEL_NAME, "production")
    model = mlflow.sklearn.load_model(f"models:/{MODEL_NAME}@production")
    stats_path = mlflow.artifacts.download_artifacts(run_id=mv.run_id, artifact_path="driver_stats.csv")
    stats = pd.read_csv(stats_path, index_col="driver_id")["driver_late_rate"].to_dict()
    default = float(client.get_run(mv.run_id).data.params["default_driver_rate"])
    return model, stats, default


def features_for(request: dict) -> pd.DataFrame:
    _, stats, default = load()
    requests = pd.DataFrame([request])
    return build_features(requests, lookup_driver_rates(requests, stats, default))


def predict(request: dict) -> float:
    """Probability that this delivery will be late."""
    model, _, _ = load()
    return float(model.predict_proba(features_for(request))[0, 1])
