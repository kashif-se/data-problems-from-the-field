import job


def test_counts_are_parsed(spark):
    df = spark.createDataFrame([("1,204",), ("1.2k",), ("3M",), ("87",)], "streams STRING")
    got = [r[0] for r in df.select(job.parse_count("streams")).collect()]
    assert got == [1204, 1200, 3_000_000, 87]


def test_latest_ingest_wins(spark):
    df = spark.createDataFrame(
        [("T1", "2026-10-02 09:00:00", 10), ("T1", "2026-10-05 09:00:00", 50)],
        "track_id STRING, ingested_at STRING, streams INT")
    rows = job.latest_per_track(df).collect()
    assert len(rows) == 1 and rows[0].streams == 50


def test_one_row_per_track(spark, tmp_path):
    out = job.run(spark, "2026-10-15", out=str(tmp_path / "out"))
    assert out.count() > 0
    assert out.count() == out.select("track_id").distinct().count()


def test_ranks_start_at_one(spark, tmp_path):
    out = job.run(spark, "2026-10-15", out=str(tmp_path / "out"))
    firsts = out.groupBy("artist_id").min("rank").collect()
    assert all(r[1] == 1 for r in firsts)
