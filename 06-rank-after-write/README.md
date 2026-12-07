# 06. The rank that changed after it was written

A music platform shows artists a dashboard: for each release month, their tracks ranked by save rate (saves divided by streams). Rank 1 is the track listeners kept most that month.

Track stats are scraped every few days and land in one folder per ingest day. A PySpark job turns them into the dashboard. The job went live on 1 October. It runs every morning with the day's date, ranks the tracks and overwrites that month's partition. It's quick, the tests pass, and re-running a day doesn't duplicate anything.

Then an artist wrote in. Their single "Hour Motion" came out on 27 October and has 1.77 million streams. It isn't on their October dashboard at all.

Support ran a check against the raw scrapes:

```
month      scraped  on dashboard  missing  old streams
2026-09        194             0      194            0
2026-10        582           383      199          349
2026-11        110            75       35            0
```

A third of October's tracks are missing, and most of the ones that are there show stream counts from days ago. Nothing failed and no error was logged. Your job is to find out why, fix the job, and prove the dashboard now matches the data.

## Setup

You need Python 3.10 to 3.12 and Java 17 (PySpark 4 needs both). No Docker, no cloud account.

```bash
cd 06-rank-after-write
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

pytest                           # everything passes. That's the point.
python run_daily.py              # replays production: one run per day, 1 Oct to 10 Nov
python check.py                  # the table above
```

On a Mac with Homebrew: `brew install openjdk@17` and `export JAVA_HOME=/opt/homebrew/opt/openjdk@17`.

## The files

| File | What it does |
|---|---|
| `data/landing/ingest_date=YYYY-MM-DD/` | Scraped track stats, one JSON line per scrape. A track is scraped every 2 to 4 days, so it appears many times with growing numbers. |
| `job.py` | The daily job: reads the landing data, cleans it, keeps the latest scrape per track, ranks, and writes `out/track_rank/release_month=YYYY-MM/`. |
| `run_daily.py` | Runs `job.run()` once per day over a date range, the way the scheduler does. |
| `check.py` | Compares the output with the raw scrapes, using plain Python and none of the job's code. |

Each landing row has `track_id`, `artist_id`, `title`, `released_at` (epoch), `streams` and `saves` (text, as scraped), and `ingested_at`.

## Your task

1. Explain why tracks are missing and why the numbers are old. There's more than one reason. For each, say which column of the check it shows up in.
2. Fix the job so that a track scraped late, or scraped again with new numbers, updates the month it belongs to, even if that month's run has already happened.
3. Make each daily run read only that day's new data, not every file since the start. Today it reads 41 days of files on 10 November, and it will keep growing.
4. Decide what the dashboard should show when a count can't be read ("n/a", empty, negative). Write the rule down and make the code follow it.
5. Make re-runs safe: running any day again, in any order, gives the same output.
6. Add tests that would have caught each problem.

## Done when

- [ ] `pytest` passes, including your new tests.
- [ ] `python run_daily.py && python check.py` shows 0 missing and 0 old streams for every month.
- [ ] Running every day in order gives exactly the same output as computing everything from scratch in one go. A test proves it.
- [ ] Running an earlier day again afterwards changes nothing. A test proves it.
- [ ] A daily run reads only that day's landing folder. A test proves it.
- [ ] A track whose save count can't be read is not ranked as if it had 0 saves.
- [ ] You can explain the bug to the artist in two sentences.

## Hints

Try these one at a time, only if you're stuck.

<details>
<summary>Hint 1</summary>

Pick an October track that check.py says is missing. Find it in the landing files. When was it first scraped? Which run would have written it?
</details>

<details>
<summary>Hint 2</summary>

Look at `released_at` across a few files. Do all the numbers have the same number of digits?
</details>

<details>
<summary>Hint 3</summary>

`run()` writes one partition: the run date's month. Which run is the last one ever to write October? What arrives after it?
</details>

<details>
<summary>Hint 4</summary>

A rank compares a track with the other tracks of the same artist and month. So when one track's numbers change, every rank in that artist's month can change, and the whole month partition has to be rewritten, not just the new row.
</details>

<details>
<summary>Hint 5</summary>

To rewrite October on 4 November without rereading every landing file, you need October's current state somewhere. Keep a table with the latest scrape per track, partitioned by release month. Each run merges the day's new rows into the months they touch, then re-ranks only those months. Careful: Spark reads lazily, so reading a partition and overwriting it in the same job can delete the data before it's read.
</details>

## Going further

- The scraper sometimes sends a newer scrape with an unreadable count. Should the dashboard keep the last good number instead? What could go wrong?
- One artist has far more tracks than the rest. At a billion rows, where does that hurt, and what would you do?
- Move the output to Iceberg or Delta and replace the partition overwrite with `MERGE INTO`. What gets simpler?

## Solution

There's a worked solution on the [`solutions`](https://github.com/kashif-se/data-problems-from-the-field/tree/solutions/06-rank-after-write) branch. Try it yourself first.
