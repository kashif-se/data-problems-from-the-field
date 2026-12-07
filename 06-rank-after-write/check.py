"""What the dashboard shows against what was scraped.

Reads the landing files with plain Python (no code from job.py) and
compares each release month with the job's output.

    python run_daily.py && python check.py
"""
import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

LANDING, OUT = Path("data/landing"), Path("out/track_rank")


def count(v):
    m = re.fullmatch(r"([0-9.]+)([km]?)", (v or "").strip().lower().replace(",", ""))
    return round(float(m[1]) * {"k": 1e3, "m": 1e6, "": 1}[m[2]]) if m else None


latest = {}
for f in sorted(LANDING.glob("ingest_date=*/*.jsonl")):
    for line in f.open():
        r = json.loads(line)
        if r["track_id"] not in latest or r["ingested_at"] >= latest[r["track_id"]]["ingested_at"]:
            latest[r["track_id"]] = r

source = defaultdict(set)
for r in latest.values():
    ts = r["released_at"] / 1000 if r["released_at"] > 1e11 else r["released_at"]
    source[datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m")].add(r["track_id"])

shown, stale = defaultdict(set), defaultdict(int)
if OUT.exists():
    from job import spark_session  # only to read the parquet output
    for row in spark_session().read.parquet(str(OUT)).collect():
        m = str(row.release_month)
        shown[m].add(row.track_id)
        scraped = count(latest[row.track_id]["streams"])
        if scraped is not None and scraped != row.streams:
            stale[m] += 1

print(f"\n{'month':<9}{'scraped':>9}{'on dashboard':>14}{'missing':>9}{'old streams':>13}")
for m in sorted(set(source) | set(shown)):
    print(f"{m:<9}{len(source[m]):>9}{len(shown[m]):>14}{len(source[m] - shown[m]):>9}{stale[m]:>13}")
