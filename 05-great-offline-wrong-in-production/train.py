"""Train the late-delivery model, log it to MLflow, and promote it only if it beats what's live."""
import hashlib
from pathlib import Path

import mlflow
import pandas as pd
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

from features import FEATURE_VERSION, FEATURES, build_features, prior_driver_rates, to_requests
from settings import MODEL_NAME

TEST_FROM = "2026-10-01"  # train on everything before, test on everything from this date
# MLflow saves sklearn models with skops, which only loads types you've said you trust.
TRUSTED_TYPES = ["sklearn.ensemble._hist_gradient_boosting.predictor.TreePredictor"]


def should_promote(new_auc, champion_auc, baseline_auc):
    """Replace production only if the new model beats both the live model and a simple baseline."""
    if new_auc <= baseline_auc:
        return False
    return champion_auc is None or new_auc > champion_auc


def champion_auc(X_test, y_test):
    """Score the current production model on the same test rows.

    None if there isn't one, or if it was built on different feature code: its score on
    today's features says nothing about how it behaves live. That swap is a human decision.
    """
    try:
        mv = MlflowClient().get_model_version_by_alias(MODEL_NAME, "production")
    except MlflowException:
        return None
    if mlflow.get_run(mv.run_id).data.params.get("feature_version") != FEATURE_VERSION:
        print(f"production is version {mv.version}, built on other feature code: not compared")
        return None
    model = mlflow.sklearn.load_model(f"models:/{MODEL_NAME}@production")
    return roc_auc_score(y_test, model.predict_proba(X_test)[:, 1])


def main(path="data/deliveries.csv"):
    df = pd.read_csv(path)
    when = pd.to_datetime(df["pickup_time"])
    default = df.loc[when < TEST_FROM, "late"].mean()

    X = build_features(to_requests(df), prior_driver_rates(df, default))
    y = df["late"]
    train, test = when < TEST_FROM, when >= TEST_FROM

    model = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, random_state=0)
    model.fit(X[train], y[train])
    auc = roc_auc_score(y[test], model.predict_proba(X[test])[:, 1])
    baseline = roc_auc_score(y[test], X.loc[test, "driver_late_rate"])
    champion = champion_auc(X[test], y[test])
    promote = should_promote(auc, champion, baseline)

    # Snapshot the service uses: each driver's rate over all history up to now.
    df.groupby("driver_id")["late"].mean().rename("driver_late_rate").to_csv("driver_stats.csv")

    with mlflow.start_run() as run:
        mlflow.log_params({
            "data_file": path,
            "data_sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
            "rows": len(df),
            "train_from": when[train].min().date(), "train_to": when[train].max().date(),
            "test_from": when[test].min().date(), "test_to": when[test].max().date(),
            "features": ",".join(FEATURES),
            "feature_version": FEATURE_VERSION,
            "default_driver_rate": round(default, 6),
        })
        mlflow.log_metrics({"test_auc": auc, "baseline_auc": baseline,
                            **({"champion_auc": champion} if champion is not None else {})})
        mlflow.set_tag("promoted", promote)
        mlflow.log_artifact("driver_stats.csv")
        info = mlflow.sklearn.log_model(model, name="model", registered_model_name=MODEL_NAME,
                                        input_example=X[test].head(3), skops_trusted_types=TRUSTED_TYPES)

    version = info.registered_model_version
    if promote:
        MlflowClient().set_registered_model_alias(MODEL_NAME, "production", version)
    print(f"test AUC {auc:.3f}  baseline {baseline:.3f}  production {champion if champion is None else round(champion, 3)}"
          f"  version {version}  promoted={promote}")
    return auc, version, promote


if __name__ == "__main__":
    main()
