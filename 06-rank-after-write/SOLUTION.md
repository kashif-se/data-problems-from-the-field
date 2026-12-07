# Solution: the rank that changed after it was written

## What was wrong

Three problems, and the tests checked none of them.

**1. Each month was written once and never again.** `run()` ranked everything it read, then kept only the run date's month and overwrote that partition. The last run ever to write October was the one on 31 October. Scrapes keep arriving after a month ends: tracks released on 27 October first scraped on 4 November, and new stream counts for every October track. None of it reached the dashboard. This is the "old streams" column (349 of 383 October tracks) and part of "missing". It's also why September was empty: the job went live on 1 October, so no run ever had September as its month.

The fix can't be "also write the new row". A rank compares a track with the other tracks of the same artist and month. When one track's numbers change, every rank for that artist's month can change, so the whole month has to be recomputed and rewritten.

**2. Release times came in two units.** Most scrapes send `released_at` in milliseconds, some in seconds. The job read everything as milliseconds, so a track in seconds was "released" in January 1970 and fell out of every month's filter. That's most of "missing": 173 of October's 199.

**3. Unreadable counts became zero.** "n/a", empty and negative counts were turned into 0. A track whose save count didn't parse got a save rate of 0 and ranked last, as if nobody had saved it. Unknown is not zero.

And the job read every landing folder since 1 October on every run. That's 41 folders on 10 November, growing every day.

In plain words for the artist: the dashboard filled in each month once, at the end of that month, and never went back. Your single was first picked up after October closed, so it was never added.

## The fix

- **Keep the latest state, not just the output.** A second table, `out/tracks_latest`, holds the latest scrape per track, partitioned by release month.
- **Read one day.** Each run reads only `ingest_date=<run date>`.
- **Recompute only what changed.** The run finds the months its rows belong to, merges the new rows into those months of the state table (latest `ingested_at` wins), re-ranks those months completely, and overwrites exactly those partitions in both tables (`partitionOverwriteMode=dynamic`). A late October scrape on 4 November rewrites October.
- **Materialise before overwriting.** The merged data comes from the same partitions it's about to overwrite. Spark is lazy, so without `localCheckpoint()` the overwrite would delete files the plan still has to read.
- **Both time units.** A value at or above 100,000,000,000 is milliseconds, anything below is seconds. Seconds won't reach that number until the year 5138.
- **Unknown stays unknown.** Unreadable or negative counts are null. A null save rate ranks after every known one and is never shown as 0%.
- **Deterministic ties.** Two scrapes with the same `ingested_at` are ordered by streams and saves, so a re-run always keeps the same row.

Re-runs are now safe in any order: running 28 October again after 10 November merges older rows that lose to the newer ones already in the state table, so nothing changes.

## The tests that would have caught it

- `test_late_track_updates_its_own_month`: a track released 27 October, first scraped 4 November, ends up in October.
- `test_daily_runs_match_a_full_rebuild`: running every day from 25 October to 6 November gives exactly what `full_rebuild()` computes in one go from the same files.
- `test_rerunning_an_earlier_day_changes_nothing`: run 28 October again at the end, and the output is identical.
- `test_a_run_reads_only_its_own_day`: the input files are all from that day's folder.
- `test_seconds_and_millis_land_in_the_same_month`: the same instant in both units gives the same month.
- `test_unreadable_counts_are_unknown_not_zero` and `test_track_with_unknown_saves_has_no_save_rate`.

The old tests passed because each one looked at a single run in isolation: counts parse, one row per track, ranks start at 1. None of them ran two days in a row, and that's where every one of these bugs lives.

## Results

| | Before | After |
|---|---|---|
| September tracks on the dashboard | 0 of 194 | 194 of 194 |
| October tracks on the dashboard | 383 of 582 | 582 of 582 |
| November tracks on the dashboard | 75 of 110 | 110 of 110 |
| October tracks with old stream counts | 349 | 0 |
| Landing folders read on 10 November | 41 | 1 |
| Daily runs equal a full rebuild | not checked | yes, tested |

"Hour Motion" is now on its artist's October dashboard: rank 10 of 20, with 1.77 million streams and a 6.3% save rate.

## At real scale

On Iceberg or Delta the state table becomes a `MERGE INTO` on `track_id`, and the re-rank reads only the touched months. Partition the output by month and cluster by artist, so a month's rewrite doesn't scan the rest. If one huge artist makes a month's re-rank slow, that's the place for adaptive query execution's skew handling, or for ranking that artist in its own task.
