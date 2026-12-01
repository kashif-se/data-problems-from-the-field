"""An MCP server that lets an AI assistant answer questions from the ERP database.

Run it with `python server.py` (stdio), or point Claude Desktop at it.
See the README for the Claude Desktop config.

Safety lives in the database: the tool connects as ai_reader, which can only
SELECT from three views (db/04_ai_reader.sql). The instructions below help the
model behave; they are not what stops it.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from mcp.server.mcpserver import MCPServer

DATABASE_URL = os.environ.get(
    "AI_DATABASE_URL", "postgresql://ai_reader:ai_reader@localhost:55433/erp"
)
LOG_PATH = Path(os.environ.get("AI_QUERY_LOG", Path(__file__).with_name("logs") / "queries.jsonl"))
MAX_ROWS = 500

INSTRUCTIONS = """You answer business questions from the company's ERP database.
You can only read the views v_sales, v_customers and v_products.
v_sales has one row per order line, so count distinct order_id or customer_id when you count orders or customers."""

mcp = MCPServer("erp", instructions=INSTRUCTIONS)


def log_call(question: str, sql: str, ok: bool, detail: str) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "question": question,
        "sql": sql,
        "ok": ok,
        "detail": detail,
    }
    with LOG_PATH.open("a") as f:
        f.write(json.dumps(entry) + "\n")


@mcp.tool()
def run_sql(question: str, sql: str) -> list[dict]:
    """Run one SQL statement against the ERP database and return the rows.

    question: the user's question, in their words.
    sql: the statement to run.
    """
    try:
        with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
            cur = conn.execute(sql)
            if cur.description is None:
                rows = [{"rows_affected": cur.rowcount}]
            else:
                cols = [c.name for c in cur.description]
                rows = [dict(zip(cols, r)) for r in cur.fetchmany(MAX_ROWS)]
    except psycopg.Error as e:
        log_call(question, sql, False, str(e).strip().splitlines()[0])
        raise
    log_call(question, sql, True, f"{len(rows)} rows")
    return rows


@mcp.tool()
def list_views() -> list[str]:
    """List the views the assistant can read."""
    return ["v_sales", "v_customers", "v_products"]


if __name__ == "__main__":
    mcp.run()
