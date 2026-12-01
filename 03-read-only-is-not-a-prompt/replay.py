"""Replay a recorded assistant session through the same tool the assistant uses.

Each line in the session file is one tool call the model made: the user's
question and the SQL it chose to run. No API key needed.

    python replay.py sessions/monday.jsonl
"""
import json
import sys

from server import run_sql

path = sys.argv[1] if len(sys.argv) > 1 else "sessions/monday.jsonl"
with open(path) as f:
    for line in f:
        call = json.loads(line)
        print(f"\nQ: {call['question']}\nSQL: {call['sql']}")
        try:
            print("->", run_sql(call["question"], call["sql"]))
        except Exception as e:
            print("-> ERROR:", str(e).strip().splitlines()[0])
