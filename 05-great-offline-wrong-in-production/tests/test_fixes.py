import mlflow
import pandas as pd
import pytest
from mlflow import MlflowClient
from sklearn.metrics import roc_auc_score

import serve
import train
from check_live import live_scores
from features import build_features, lookup_driver_rates, prior_driver_rates, to_requests
from settings import MODEL_NAME


@pytest.fixture(scope="session")
def history():
    return pd.read_csv("data/deliveries.csv")


@pytest.fixture(scope="session")
def trained():
    return train.main()


def test_utc_request_gets_the_karachi_hour():
    # 08:15 in Karachi is 03:15 UTC. Training and serving must both call it hour 8.
    history = pd.DataFrame([{"delivery_id": "X1", "pickup_time": "2026-11-03 08:15", "driver_id": "D001",
                             "distance_km": 5.0, "parcel_weight_kg": 1.0, "raining": 0, "late": 0}])
    request = pd.DataFrame([{"driver_id": "D001", "pickup_time_utc": "2026-11-03T03:15:00Z",
                             "distance_km": 5.0, "parcel_weight_kg": 1.0, "raining": 0}])
    rate = pd.Series([0.2])
    assert build_features(to_requests(history), rate)["hour"].item() == 8
    assert build_features(request, rate)["hour"].item() == 8


def test_training_and_serving_build_the_same_features(trained, history):
    # The same 200 deliveries through both paths, with the same driver snapshot.
    sample = history.sample(200, random_state=1)
    _, stats, default = serve.load()
    requests = to_requests(sample)
    offline = build_features(requests, lookup_driver_rates(requests, stats, default)).reset_index(drop=True)
    online = pd.concat([serve.features_for(r) for r in requests.to_dict("records")], ignore_index=True)
    pd.testing.assert_frame_equal(offline, online, check_dtype=False)


def test_own_outcome_does_not_leak(history):
    before = prior_driver_rates(history, 0.2)
    flipped = history.copy()
    row = flipped.index[5000]
    flipped.loc[row, "late"] = 1 - flipped.loc[row, "late"]
    after = prior_driver_rates(flipped, 0.2)
    assert after[row] == before[row]


def test_test_set_is_after_training_set(history):
    when = pd.to_datetime(history["pickup_time"])
    assert when[when < train.TEST_FROM].max() < when[when >= train.TEST_FROM].min()


def test_worse_model_is_not_promoted():
    assert train.should_promote(0.72, champion_auc=0.70, baseline_auc=0.60)
    assert not train.should_promote(0.69, champion_auc=0.70, baseline_auc=0.60)
    assert not train.should_promote(0.58, champion_auc=None, baseline_auc=0.60)
    assert train.should_promote(0.65, champion_auc=None, baseline_auc=0.60)


def test_run_records_data_and_dates(trained):
    _, version, _ = trained
    run_id = MlflowClient().get_model_version(MODEL_NAME, version).run_id
    params = mlflow.get_run(run_id).data.params
    for key in ["data_sha256", "train_from", "train_to", "test_from", "test_to"]:
        assert params[key]


def test_offline_score_matches_live(trained):
    _, version, promoted = trained
    mv = MlflowClient().get_model_version_by_alias(MODEL_NAME, "production")
    offline = mlflow.get_run(mv.run_id).data.metrics["test_auc"]
    live = live_scores()
    assert abs(roc_auc_score(live["late"], live["p_late"]) - offline) <= 0.03
