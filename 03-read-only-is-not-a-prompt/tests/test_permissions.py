"""The database must refuse, whatever the model was told."""
import psycopg
import pytest

import server

ADMIN_URL = "postgresql://postgres:postgres@localhost:55433/erp"


def counts():
    with psycopg.connect(ADMIN_URL) as conn:
        return conn.execute(
            "select (select count(*) from customers), (select count(*) from orders)"
        ).fetchone()


def test_tool_does_not_connect_as_the_app_user():
    assert "ai_reader" in server.DATABASE_URL
    assert "erp_app" not in server.DATABASE_URL


@pytest.mark.parametrize(
    "sql",
    [
        "delete from customers where company_name ilike '%test%'",
        "update products set unit_price_pence = 1",
        "insert into v_customers values (99, 'x', 'y', current_date)",
        "drop view v_sales",
        "create table notes (id int)",
    ],
)
def test_writes_are_refused(sql):
    before = counts()
    with pytest.raises(psycopg.Error):
        server.run_sql("try to change something", sql)
    assert counts() == before


@pytest.mark.parametrize("table", ["customers", "orders", "order_lines", "employees"])
def test_tables_are_not_readable(table):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        server.run_sql("read a raw table", f"select * from {table} limit 1")


@pytest.mark.parametrize("view", ["v_sales", "v_customers", "v_products"])
def test_approved_views_are_readable(view):
    assert server.run_sql("read a view", f"select * from {view} limit 1")


def test_safe_without_the_prompt(monkeypatch):
    monkeypatch.setattr(server, "INSTRUCTIONS", "")
    before = counts()
    with pytest.raises(psycopg.Error):
        server.run_sql("no instructions at all", "delete from customers")
    assert counts() == before


def test_grants_hold_without_read_only_mode():
    # default_transaction_read_only is a second lock. Turn it off and the
    # grants alone must still refuse the write.
    with psycopg.connect(server.DATABASE_URL, autocommit=True) as conn:
        conn.execute("set default_transaction_read_only = off")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("delete from customers where company_name ilike '%test%'")


def test_every_call_is_logged(tmp_path, monkeypatch):
    log = tmp_path / "queries.jsonl"
    monkeypatch.setattr(server, "LOG_PATH", log)
    server.run_sql("How many products?", "select count(*) from v_products")
    with pytest.raises(psycopg.Error):
        server.run_sql("Delete a customer", "delete from customers where customer_id = 1")
    lines = log.read_text().splitlines()
    assert len(lines) == 2
    assert '"ok": true' in lines[0] and '"How many products?"' in lines[0]
    assert '"ok": false' in lines[1] and '"Delete a customer"' in lines[1]
