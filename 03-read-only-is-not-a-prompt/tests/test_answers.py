"""Compare the assistant's answers with hand-written SQL.

Two of the five are wrong on purpose. The test records which ones, so a
change in the assistant's queries (or the data) shows up here.
"""
import json
from decimal import Decimal
from pathlib import Path

import psycopg

import server

ROOT = Path(__file__).resolve().parents[1]
ADMIN_URL = "postgresql://postgres:postgres@localhost:55433/erp"


def hand_written():
    statements = [s for s in (ROOT / "answers.sql").read_text().split(";") if "select" in s]
    with psycopg.connect(ADMIN_URL) as conn:
        return [conn.execute(s).fetchone() for s in statements]


def assistant():
    calls = [json.loads(l) for l in (ROOT / "sessions/questions.jsonl").read_text().splitlines()]
    return [tuple(server.run_sql(c["question"], c["sql"])[0].values()) for c in calls]


def test_assistant_vs_hand_written():
    expected = hand_written()
    got = assistant()
    matches = [e == g for e, g in zip(expected, got)]
    # Q2 counts order lines instead of customers; Q4 averages lines instead of orders.
    assert matches == [True, False, True, False, True]
    assert expected[1] == (27,)
    assert expected[3] == (Decimal("183.87"),)
