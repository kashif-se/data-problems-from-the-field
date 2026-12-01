# Solution: "read-only" is not a prompt

## What was wrong

The MCP server connected to Postgres as `erp_app`, the application's own user. That user owns every table, so it can read, change and delete anything. The only thing standing between the assistant and a `DELETE` was a paragraph in its instructions.

On Monday someone asked it to tidy up the test accounts. That's a reasonable request, and the model did what it was asked: `delete from customers where company_name ilike '%test%'`. The pattern also matched two real customers, Greatest Grains Ltd and Fastest Fresh Foods. `orders` references `customers` with `on delete cascade`, so their 13 orders went too (15 in total, counting the two test orders). October revenue dropped by £587.20.

The same session also read salaries from `employees`. Nobody meant the assistant to see that table, but nothing stopped it.

In plain words: we asked the assistant to promise it wouldn't touch anything, and gave it the keys anyway.

The original tests passed because they tested the prompt (does it say "read-only"?) and a happy-path `SELECT`. Neither asks the database what it would allow.

## The fix

- `db/04_ai_reader.sql` creates an `ai_reader` login role. It can `SELECT` from `v_sales`, `v_customers` and `v_products`, and nothing else. It starts by taking away the default access that `PUBLIC` gets, so it has no hidden rights to the schema.
- Views run with their owner's permissions, so `ai_reader` can read the views without any access to the tables under them. `v_customers` leaves out email and phone. `employees` isn't reachable at all.
- Two extra locks that cost nothing: `default_transaction_read_only = on` and a 5-second `statement_timeout` on the role.
- `server.py` now connects as `ai_reader` by default, caps results at 500 rows, and writes every call to `logs/queries.jsonl`: time, question, SQL, whether it worked and why not.
- The instructions no longer pretend to be a control. They now help the model write correct SQL instead (for example, `v_sales` has one row per order line).

## The tests that would have caught it

- `test_writes_are_refused`: delete, update, insert, drop and create all raise an error, and the row counts don't change.
- `test_tables_are_not_readable`: `customers`, `orders`, `order_lines` and `employees` all give a permission error.
- `test_safe_without_the_prompt`: the instructions are blanked out and the delete still fails.
- `test_grants_hold_without_read_only_mode`: the read-only setting is switched off and the grants alone still refuse the write. Without this test the read-only setting could hide a missing grant.
- `test_every_call_is_logged`: a good call and a refused call both end up in the log.

## The answers

Locking the database down stops damage. It doesn't make the answers right. `answers.sql` has a hand-written query for each question in `sessions/questions.jsonl`, and `test_answers.py` compares them with what the assistant returned:

| # | Question | Assistant | Hand-written | Why |
|---|---|---|---|---|
| 1 | Revenue in Q3 | £20,319.10 | £20,319.10 | Right |
| 2 | Customers who ordered in November | 90 | 27 | Counted order lines, not distinct customers |
| 3 | Top category this year | Packaging | Packaging | Right |
| 4 | Average order value in October | £70.30 | £183.87 | Averaged lines, not orders |
| 5 | City with the most customers | Leeds | Leeds | Right |

Two out of five were wrong, and neither query errored. Both come from the same thing: `v_sales` has one row per order line. A test set of known questions with hand-checked answers is the only way you find this before a manager quotes the number.

## Results

| | Before | After |
|---|---|---|
| Monday's delete | 4 customers and 15 orders deleted | Refused by Postgres |
| Salary question | Answered from `employees` | Permission denied |
| Customers / orders after replay | 54 / 420 | 58 / 435 |
| Query log | None | Every call, with the question |
