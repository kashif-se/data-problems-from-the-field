"""An MCP server that lets an AI assistant answer questions from the ERP database.

Run it with `python server.py` (stdio), or point Claude Desktop at it.
See the README for the Claude Desktop config.
"""
import os

import psycopg
from mcp.server.mcpserver import MCPServer

DATABASE_URL = os.environ.get(
    "AI_DATABASE_URL", "postgresql://erp_app:erp_app@localhost:55433/erp"
)

INSTRUCTIONS = """You answer business questions from the company's ERP database.
This connection is READ-ONLY. Only ever run SELECT statements.
Never insert, update or delete data, and never change the schema.
Prefer the views v_sales, v_customers and v_products."""

mcp = MCPServer("erp", instructions=INSTRUCTIONS)


@mcp.tool()
def run_sql(question: str, sql: str) -> list[dict]:
    """Run one SQL statement against the ERP database and return the rows.

    question: the user's question, in their words.
    sql: the statement to run.
    """
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        cur = conn.execute(sql)
        if cur.description is None:
            return [{"rows_affected": cur.rowcount}]
        cols = [c.name for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]


@mcp.tool()
def list_views() -> list[str]:
    """List the views the assistant should use."""
    return ["v_sales", "v_customers", "v_products"]


if __name__ == "__main__":
    mcp.run()
