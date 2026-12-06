"""Feature code shared by training and serving. Both paths go through build_features()."""
import pandas as pd

FEATURES = ["hour", "distance_km", "parcel_weight_kg", "raining", "driver_late_rate"]
LOCAL_TZ = "Asia/Karachi"
# Bump when the feature code changes. Models built on different feature code are not compared directly.
FEATURE_VERSION = "2"


def to_requests(history: pd.DataFrame) -> pd.DataFrame:
    """Rewrite history rows in the shape the dispatch app sends (UTC timestamps)."""
    out = history.copy()
    local = pd.to_datetime(out["pickup_time"]).dt.tz_localize(LOCAL_TZ)
    out["pickup_time_utc"] = local.dt.tz_convert("UTC").dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return out.drop(columns="pickup_time")


def prior_driver_rates(history: pd.DataFrame, default: float) -> pd.Series:
    """Each driver's late rate from their earlier deliveries only, so a row never sees its own outcome."""
    h = history.assign(_t=pd.to_datetime(history["pickup_time"])).sort_values(["_t", "delivery_id"])
    g = h.groupby("driver_id")["late"]
    earlier_late = g.cumsum() - h["late"]
    earlier_count = g.cumcount()
    rate = (earlier_late / earlier_count.where(earlier_count > 0)).fillna(default)
    return rate.reindex(history.index)


def lookup_driver_rates(requests: pd.DataFrame, stats: dict, default: float) -> pd.Series:
    """Late rate from the history snapshot; drivers we've never seen get the overall rate."""
    return requests["driver_id"].map(stats).astype(float).fillna(default)


def build_features(requests: pd.DataFrame, driver_late_rate: pd.Series) -> pd.DataFrame:
    hour = pd.to_datetime(requests["pickup_time_utc"], utc=True).dt.tz_convert(LOCAL_TZ).dt.hour
    out = requests[["distance_km", "parcel_weight_kg", "raining"]].copy()
    out["hour"] = hour.values
    out["driver_late_rate"] = driver_late_rate.values
    return out[FEATURES]
