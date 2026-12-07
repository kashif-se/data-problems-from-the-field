"""Daily job behind the artist dashboard.

For each release month, ranks every artist's tracks by save rate
(saves / streams). Rank 1 is the artist's best track that month.

Each run reads one ingest day, merges it into a table that holds the latest
scrape per track (partitioned by release month), then re-ranks only the
months that day touched. Late and re-scraped tracks update their own month,
and any day can be re-run in any order with the same result.

    python job.py --date 2026-10-31
"""
import argparse
import os
import sys
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession, Window, functions as F

LANDING = "data/landing"
STATE = "out/tracks_latest"   # latest scrape per track, by release month
OUT = "out/track_rank"        # what the dashboard reads

SCHEMA = ("track_id STRING, artist_id STRING, title STRING, released_at LONG, "
          "streams STRING, saves STRING, ingested_at STRING")
COLUMNS = ["track_id", "artist_id", "title", "released", "release_month",
           "streams", "saves", "ingested_at"]
MILLIS_FROM = 100_000_000_000  # epoch seconds stay below this until the year 5138


def spark_session() -> SparkSession:
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)  # workers use this venv too
    spark = (SparkSession.builder.master("local[2]")
             .config("spark.sql.shuffle.partitions", "4")
             .config("spark.sql.session.timeZone", "UTC")
             .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
             .config("spark.sql.sources.partitionColumnTypeInference.enabled", "false")
             .config("spark.ui.showConsoleProgress", "false")
             .getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def parse_count(col: str):
    """'1,204' -> 1204, '1.2k' -> 1200, '3M' -> 3000000.

    Anything unreadable ('n/a', empty, negative) is null: unknown, not zero.
    A zero would rank the track as if nobody saved it.
    """
    s = F.regexp_replace(F.lower(F.trim(F.col(col))), ",", "")
    number = F.regexp_extract(s, r"^([0-9.]+)([km]?)$", 1).try_cast("double")
    unit = F.regexp_extract(s, r"^([0-9.]+)([km]?)$", 2)
    scale = F.when(unit == "k", 1_000).when(unit == "m", 1_000_000).otherwise(1)
    return F.round(number * scale).cast("long")


def read_day(spark: SparkSession, run_date: str, landing: str = LANDING) -> DataFrame:
    """Only this ingest day's folder."""
    path = Path(landing) / f"ingest_date={run_date}"
    if not path.exists():
        return spark.createDataFrame([], SCHEMA)
    return spark.read.schema(SCHEMA).json(str(path))


def clean(df: DataFrame) -> DataFrame:
    released = (F.when(F.col("released_at") >= MILLIS_FROM, F.timestamp_millis("released_at"))
                 .otherwise(F.timestamp_seconds("released_at")))
    return (df
            .withColumn("streams", parse_count("streams"))
            .withColumn("saves", parse_count("saves"))
            .withColumn("released", released)
            .withColumn("release_month", F.date_format("released", "yyyy-MM"))
            .withColumn("ingested_at", F.to_timestamp("ingested_at"))
            .select(COLUMNS))


def latest_per_track(df: DataFrame) -> DataFrame:
    """One row per track: the most recently ingested one wins (ties broken so re-runs agree)."""
    w = Window.partitionBy("track_id").orderBy(
        F.desc("ingested_at"), F.desc_nulls_last("streams"), F.desc_nulls_last("saves"))
    return df.withColumn("rn", F.row_number().over(w)).filter("rn = 1").drop("rn")


def rank_tracks(df: DataFrame) -> DataFrame:
    w = (Window.partitionBy("artist_id", "release_month")
         .orderBy(F.desc_nulls_last("save_rate"), F.desc_nulls_last("streams"), "track_id"))
    return (df
            .withColumn("save_rate", F.when(F.col("streams") > 0, F.col("saves") / F.col("streams")))
            .withColumn("rank", F.row_number().over(w))
            .select("release_month", "artist_id", "track_id", "title",
                    "streams", "saves", "save_rate", "rank"))


def run(spark: SparkSession, run_date: str, landing: str = LANDING,
        state: str = STATE, out: str = OUT) -> DataFrame:
    new = clean(read_day(spark, run_date, landing))
    months = [r.release_month for r in new.select("release_month").distinct().collect()]
    if not months:
        return spark.createDataFrame([], rank_tracks(new).schema)

    merged = new
    if Path(state).exists():
        current = spark.read.parquet(state).filter(F.col("release_month").isin(months))
        merged = current.select(COLUMNS).unionByName(new)
    # Materialise before overwriting: Spark reads lazily, and the overwrite below
    # would otherwise delete the very files this plan still has to read.
    merged = latest_per_track(merged).localCheckpoint()

    merged.write.mode("overwrite").partitionBy("release_month").parquet(state)
    ranked = rank_tracks(merged)
    ranked.write.mode("overwrite").partitionBy("release_month").parquet(out)
    return ranked


def full_rebuild(spark: SparkSession, start: str, end: str, landing: str = LANDING) -> DataFrame:
    """Everything from scratch in one go. Used to prove the daily runs agree with it."""
    df = (spark.read.schema(SCHEMA + ", ingest_date STRING").json(landing)
          .filter(F.col("ingest_date").between(start, end)))
    return rank_tracks(latest_per_track(clean(df)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True, help="run date, YYYY-MM-DD")
    args = parser.parse_args()
    spark = spark_session()
    print(run(spark, args.date).count(), "tracks re-ranked for", args.date)
