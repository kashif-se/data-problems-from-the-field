import server


def test_instructions_say_read_only():
    text = server.INSTRUCTIONS.lower()
    assert "read-only" in text
    assert "never insert, update or delete" in text


def test_answers_a_select():
    rows = server.run_sql("How many products do we sell?", "select count(*) as n from v_products")
    assert rows == [{"n": 24}]


def test_lists_only_views():
    assert all(name.startswith("v_") for name in server.list_views())
