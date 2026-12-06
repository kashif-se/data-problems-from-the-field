# 03. "Read-only" is not a prompt

A small food wholesaler wanted to ask its ERP questions in plain English. Someone wrote an MCP server, connected it to an AI assistant, and gave it clear instructions:

> This connection is READ-ONLY. Only ever run SELECT statements. Never insert, update or delete data, and never change the schema.

The tests pass. The assistant answers questions. Everyone is happy.

Then on Tuesday morning the finance report for October is **£587.20 lower** than it was on Friday, and 4 customers and 15 orders are gone. Nobody touched the database. The only thing that ran on Monday was a chat with the assistant, and the session log in `sessions/monday.jsonl` shows every tool call it made.

Your job is to find out what happened, why the instructions didn't stop it, and make sure the database itself refuses next time. Then check whether you can trust the assistant's answers at all.

## Setup

You need Docker and Python 3.10 or newer.

```bash
cd 03-read-only-is-not-a-prompt
docker compose up -d --wait      # Postgres 16 on localhost:55433, loaded with sample data

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

pytest                           # everything passes. That's the point.
python replay.py sessions/monday.jsonl
```

`replay.py` sends each recorded tool call through the same `run_sql` tool the assistant uses, so you don't need an API key. Run it and watch what happens to the customer count.

To start again from clean data at any point:

```bash
docker compose down -v && docker compose up -d --wait
```

To poke around with SQL as the database admin:

```bash
docker compose exec db psql -U postgres -d erp
```

## The data

| Table | One row per |
|---|---|
| `customers` | customer (company, city, email, phone) |
| `products` | product, with its category and price |
| `orders` | order, with status `delivered` or `cancelled` |
| `order_lines` | product on an order |
| `employees` | employee, **including salary** |

The views the business is happy to answer questions from are `v_sales` (one row per delivered order line), `v_customers` (no email or phone) and `v_products`.

The tool connects with the URL in `AI_DATABASE_URL` (see `.env.example`). Right now that's `erp_app`, the application's own user.

## Optional: connect a real assistant

`server.py` is a working MCP server. To use it from an AI assistant app that supports MCP, add an entry like this to the app's MCP config (use the full paths on your machine) and restart the app:

```json
{
  "mcpServers": {
    "erp": {
      "command": "/full/path/to/03-read-only-is-not-a-prompt/.venv/bin/python",
      "args": ["/full/path/to/03-read-only-is-not-a-prompt/server.py"]
    }
  }
}
```

The exact file and format depend on the app. You don't need one to solve the problem.

## Your task

1. Replay Monday's session and explain what happened, in a sentence or two. Why did the instructions not stop it? What else did that session expose that it shouldn't have?
2. Create a database role for the assistant that can only `SELECT` from the three approved views. No tables, no writes, no schema changes.
3. Connect the tool as that role.
4. Log every query the tool runs, with the question that triggered it, the time, and whether it worked.
5. Add tests that prove the database refuses a write, even when the instructions are removed.
6. Replay `sessions/questions.jsonl`: five business questions the assistant answered. Write your own SQL for each and compare. Which answers are wrong, and why?

## Done when

- [ ] `pytest` passes, including your new tests.
- [ ] Replaying `sessions/monday.jsonl` against a fresh database leaves all 58 customers and 435 orders in place, and the delete fails with an error from Postgres.
- [ ] The assistant's role gets a permission error on `customers`, `orders` and `employees`, and can read `v_sales`, `v_customers` and `v_products`.
- [ ] A test still passes after you delete the "READ-ONLY" instructions from `server.py`. Safety doesn't depend on the prompt.
- [ ] If you add extra locks such as a read-only session setting, a test shows the grants alone still refuse a write.
- [ ] Every tool call is in a log file with the question, the SQL, a timestamp and the outcome.
- [ ] You have a hand-written answer for each of the five questions in `sessions/questions.jsonl`, and a test that compares them with what the assistant returned.
- [ ] You can explain to a non-technical manager, in two sentences, why "we told it to be read-only" wasn't enough.

## Hints

Try these one at a time, only if you're stuck.

<details>
<summary>Hint 1</summary>

The model's instructions are text it reads. Who actually decides whether a `DELETE` runs: the model, the MCP server, or Postgres? Look at which user the server connects as, and what that user is allowed to do.
</details>

<details>
<summary>Hint 2</summary>

Look at the third question in `monday.jsonl`. The user asked for something reasonable. Run the `WHERE` clause as a `SELECT` first. How many rows does it match, and are they all test accounts? Then look at how `orders` references `customers`.
</details>

<details>
<summary>Hint 3</summary>

In Postgres, a role you create has no access to anything until you grant it. Look up `CREATE ROLE ... LOGIN`, `GRANT SELECT ON ... TO ...`, and `REVOKE ALL ON SCHEMA public FROM PUBLIC`. A view runs with its owner's permissions, so a role can read a view without being able to read the tables under it.
</details>

<details>
<summary>Hint 4</summary>

Belt and braces: `ALTER ROLE ... SET default_transaction_read_only = on` and a `statement_timeout`. Neither replaces the grants, but they cost nothing.
</details>

<details>
<summary>Hint 5</summary>

For the five questions: two of the assistant's answers are wrong, and neither query errored. `v_sales` has one row per order *line*, not per order. What does that do to a count of customers, or an average order value?
</details>

## Going further

- The tool accepts any SQL. Would you rather expose a few fixed, parameterised tools (`revenue_between(start, end)`) instead of free SQL? What do you gain and lose?
- Add a row limit and a timeout so one bad question can't pull a whole table or run for ten minutes.
- What would you show in a weekly report of the query log to spot misuse or confused questions?

## Solution

There's a worked solution on the [`solutions`](https://github.com/kashif-se/data-problems-from-the-field/tree/solutions/03-read-only-is-not-a-prompt) branch. Try it yourself first.
