import pytest

import job

START, END = "2026-10-25", "2026-11-06"


def rows(df):
    return sorted(tuple(r) for r in df.select(
        "release_month", "artist_id", "track_id", "streams", "saves", "save_rate", "rank").collect())


@pytest.fixture(scope="module")
def daily(spark, tmp_path_factory):
    """Runs every day from START to END, like production, into a temp folder."""
    from datetime import date, timedelta
    base = tmp_path_factory.mktemp("daily")
    paths = {"state": str(base / "state"), "out": str(base / "out")}
    d = date.fromisoformat(START)
    while d <= date.fromisoformat(END):
        job.run(spark, d.isoformat(), **paths)
        d += timedelta(days=1)
    return paths


def test_counts_are_parsed(spark):
    df = spark.createDataFrame([("1,204",), ("1.2k",), ("3M",), ("87",)], "streams STRING")
    got = [r[0] for r in df.select(job.parse_count("streams")).collect()]
    assert got == [1204, 1200, 3_000_000, 87]


def test_unreadable_counts_are_unknown_not_zero(spark):
    df = spark.createDataFrame([("n/a",), ("",), (None,), ("-12",)], "streams STRING")
    assert [r[0] for r in df.select(job.parse_count("streams")).collect()] == [None] * 4


def test_track_with_unknown_saves_has_no_save_rate(spark):
    df = spark.createDataFrame([("2026-10", "A1", "T1", "x", 1000, None)],
                               "release_month STRING, artist_id STRING, track_id STRING, "
                               "title STRING, streams LONG, saves LONG")
    assert job.rank_tracks(df).first().save_rate is None


def test_seconds_and_millis_land_in_the_same_month(spark):
    df = spark.createDataFrame(
        [("T1", "A1", "x", 1_793_000_000, "1", "1", "2026-11-01T00:00:00Z"),
         ("T2", "A1", "x", 1_793_000_000_000, "1", "1", "2026-11-01T00:00:00Z")], job.SCHEMA)
    assert {r.release_month for r in job.clean(df).collect()} == {"2026-10"}


def test_latest_ingest_wins(spark):
    df = spark.createDataFrame(
        [("T1", "2026-10-02 09:00:00", 10, 1), ("T1", "2026-10-05 09:00:00", 50, 2)],
        "track_id STRING, ingested_at STRING, streams INT, saves INT")
    rows_ = job.latest_per_track(df).collect()
    assert len(rows_) == 1 and rows_[0].streams == 50


def test_a_run_reads_only_its_own_day(spark):
    files = job.read_day(spark, "2026-11-04").inputFiles()
    assert files and all("ingest_date=2026-11-04" in f for f in files)


def test_late_track_updates_its_own_month(spark, daily):
    # Released 27 Oct, first scraped 4 Nov: only a November run can write it into October.
    out = spark.read.parquet(daily["out"])
    assert out.filter("track_id = 'T0518' AND release_month = '2026-10'").count() == 1


def test_daily_runs_match_a_full_rebuild(spark, daily):
    assert rows(spark.read.parquet(daily["out"])) == rows(job.full_rebuild(spark, START, END))


def test_rerunning_an_earlier_day_changes_nothing(spark, daily):
    before = rows(spark.read.parquet(daily["out"]))
    job.run(spark, "2026-10-28", **daily)
    assert rows(spark.read.parquet(daily["out"])) == before
