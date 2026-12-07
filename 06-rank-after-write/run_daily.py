"""Replays production: runs the job once per day, the way the scheduler does.

    python run_daily.py                      # 2026-10-01 to 2026-11-10
    python run_daily.py 2026-10-20 2026-10-31
"""
import shutil
import sys
import time
from datetime import date, timedelta

import job


def main(start="2026-10-01", end="2026-11-10"):
    shutil.rmtree(job.OUT, ignore_errors=True)
    shutil.rmtree(job.STATE, ignore_errors=True)
    spark = job.spark_session()
    d, last = date.fromisoformat(start), date.fromisoformat(end)
    while d <= last:
        t = time.time()
        job.run(spark, d.isoformat())
        print(f"{d}  {time.time() - t:4.1f}s")
        d += timedelta(days=1)


if __name__ == "__main__":
    main(*sys.argv[1:3])
