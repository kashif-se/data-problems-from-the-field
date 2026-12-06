import pytest

import serve
import train
from features import FEATURES


@pytest.fixture(scope="session")
def trained():
    return train.main()


def test_model_beats_a_coin_toss(trained):
    auc, _, _ = trained
    assert auc > 0.5


def test_service_returns_a_probability(trained):
    request = {"driver_id": "D001", "pickup_time_utc": "2026-11-03T04:30:00Z",
               "distance_km": 6.2, "parcel_weight_kg": 2.0, "raining": 0}
    p = serve.predict(request)
    assert 0.0 <= p <= 1.0


def test_service_sends_the_features_the_model_expects(trained):
    request = {"driver_id": "D001", "pickup_time_utc": "2026-11-03T04:30:00Z",
               "distance_km": 6.2, "parcel_weight_kg": 2.0, "raining": 0}
    assert list(serve.features_for(request).columns) == FEATURES
