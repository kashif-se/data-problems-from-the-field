"""Daily job behind the artist dashboard.

For each release month, ranks every artist's tracks by save rate
(saves / streams). Rank 1 is the artist's best track that month.

    python job.py --date 2026-10-31
"""
import argparse
import os
import sys

from pyspark.sql import DataFrame, SparkSession, Window, functions as F

LANDING = "data/landing"
OUT = "out/track_rank"

SCHEMA = ("track_id STRING, artist_id STRING, title STRING, released_at LONG, "
          "streams STRING, saves STRING, ingested_at STRING, ingest_date DATE")


def spark_session() -> SparkSession:
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)  # workers use this venv too
    spark = (SparkSession.builder.master("local[2]")
             .config("spark.sql.shuffle.partitions", "4")
             .config("spark.sql.session.timeZone", "UTC")
             .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
             .config("spark.ui.showConsoleProgress", "false")
             .getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def parse_count(col: str):
    """'1,204' -> 1204, '1.2k' -> 1200, '3M' -> 3000000."""
    s = F.regexp_replace(F.lower(F.trim(F.col(col))), ",", "")
    number = F.regexp_extract(s, r"^(-?[0-9.]+)([km]?)$", 1).try_cast("double")
    unit = F.regexp_extract(s, r"^(-?[0-9.]+)([km]?)$", 2)
    scale = F.when(unit == "k", 1_000).when(unit == "m", 1_000_000).otherwise(1)
    value = F.round(number * scale).cast("long")
    return F.greatest(F.coalesce(value, F.lit(0)), F.lit(0))


def read_landing(spark: SparkSession, run_date: str, landing: str = LANDING) -> DataFrame:
    """Everything ingested up to and including the run date."""
    return (spark.read.schema(SCHEMA).json(landing)
            .filter(F.col("ingest_date") <= F.lit(run_date).cast("date")))


def clean(df: DataFrame) -> DataFrame:
    return (df
            .withColumn("streams", parse_count("streams"))
            .withColumn("saves", parse_count("saves"))
            .withColumn("released", F.timestamp_millis("released_at"))
            .withColumn("release_month", F.date_format("released", "yyyy-MM"))
            .withColumn("ingested_at", F.to_timestamp("ingested_at")))


def latest_per_track(df: DataFrame) -> DataFrame:
    """One row per track: the most recently ingested one wins."""
    w = Window.partitionBy("track_id").orderBy(F.desc("ingested_at"))
    return df.withColumn("rn", F.row_number().over(w)).filter("rn = 1").drop("rn")


def rank_tracks(df: DataFrame) -> DataFrame:
    w = (Window.partitionBy("artist_id", "release_month")
         .orderBy(F.desc_nulls_last("save_rate"), F.desc("streams"), "track_id"))
    return (df
            .withColumn("save_rate", F.when(F.col("streams") > 0, F.col("saves") / F.col("streams"))
                                      .otherwise(F.lit(0.0)))
            .withColumn("rank", F.row_number().over(w))
            .select("release_month", "artist_id", "track_id", "title",
                    "streams", "saves", "save_rate", "rank"))


def run(spark: SparkSession, run_date: str, landing: str = LANDING, out: str = OUT) -> DataFrame:
    month = run_date[:7]
    ranked = rank_tracks(latest_per_track(clean(read_landing(spark, run_date, landing))))
    result = ranked.filter(F.col("release_month") == month)
    result.write.mode("overwrite").partitionBy("release_month").parquet(out)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True, help="run date, YYYY-MM-DD")
    args = parser.parse_args()
    spark = spark_session()
    print(run(spark, args.date).count(), "tracks written for", args.date[:7])
