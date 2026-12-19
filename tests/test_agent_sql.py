"""The query path shared by the agent, the SQL page and the dashboard.

Once the dashboard is hosted, anyone who can open it can make the server run a
query: by typing SQL, or by asking the model to write it. These tests pin down
what such a query may do: read the facility database, once, briefly, and
nothing else on the machine.
"""

import os

import pytest

import agent

needs_db = pytest.mark.skipif(not os.path.exists(agent.DB), reason="database not built")


# ------------------------------------------------------- what may be sent
def test_a_select_is_allowed():
    assert agent.check_sql("SELECT count(*) FROM v_facility") is None


def test_a_with_query_is_allowed():
    assert agent.check_sql("WITH a AS (SELECT 1 AS x) SELECT x FROM a") is None


def test_a_semicolon_inside_a_string_is_not_a_second_statement():
    assert agent.check_sql("SELECT ';' AS separator") is None


def test_a_trailing_semicolon_is_allowed():
    assert agent.check_sql("SELECT 1;") is None


def test_two_statements_are_refused():
    assert "one statement" in agent.check_sql("SELECT 1; SELECT 2")


@pytest.mark.parametrize(
    "query",
    [
        "COPY (SELECT 1) TO 'out.csv'",
        "ATTACH 'other.db'",
        "CREATE TABLE t AS SELECT 1",
        "SET threads = 1",
        "INSTALL httpfs",
        "LOAD httpfs",
        "DROP VIEW v_facility",
        "EXPLAIN SELECT 1",
        "PIVOT v_facility ON state USING count(*)",
    ],
)
def test_anything_but_a_read_is_refused(query):
    assert agent.check_sql(query) is not None


def test_a_name_that_contains_a_banned_word_is_not_refused():
    # The old guard refused any query with ' update ' in it, string or not.
    assert (
        agent.check_sql("SELECT * FROM v_facility WHERE name = 'x' OR ' update ' = ''")
        is None
    )


def test_a_query_that_does_not_parse_says_why():
    assert "parse" in agent.check_sql("SELEC 1")


# --------------------------------------------- what a query may reach
@needs_db
def test_the_database_answers_a_select():
    df, err = agent.execute_sql("SELECT count(*) AS n FROM v_facility")
    assert err is None and df["n"].iloc[0] > 0


@needs_db
@pytest.mark.parametrize(
    "query",
    [
        "SELECT * FROM read_text('/etc/hosts')",
        "SELECT * FROM read_csv('/etc/hosts')",
        "SELECT * FROM glob('/etc/*')",
        "SELECT * FROM read_parquet('exports/facilities_merged.parquet')",
    ],
)
def test_a_query_cannot_read_files_on_the_server(query):
    df, err = agent.execute_sql(query)
    assert df is None and err


@needs_db
def test_a_query_cannot_read_the_environment(monkeypatch):
    # On a host the API key is an environment variable.
    monkeypatch.setenv("FACILITY_SECRET_PROBE", "secret")
    df, err = agent.execute_sql("SELECT getenv('FACILITY_SECRET_PROBE') AS v")
    assert df is None and err


@needs_db
def test_a_query_cannot_turn_file_access_back_on():
    df, err = agent.execute_sql(
        "SELECT * FROM query('SET enable_external_access = true')"
    )
    assert df is None and err


@needs_db
def test_a_long_query_is_stopped():
    df, err = agent.execute_sql(
        "SELECT count(*) FROM range(1000000000000)", timeout_s=0.5
    )
    assert df is None and "stopped" in err


@needs_db
def test_a_large_result_is_cut_and_says_so():
    df, err = agent.execute_sql("SELECT * FROM range(50)", max_rows=10)
    assert len(df) == 10 and df.attrs["truncated"]


@needs_db
def test_a_result_within_the_cap_is_not_marked_cut():
    df, err = agent.execute_sql("SELECT * FROM range(10)", max_rows=10)
    assert len(df) == 10 and not df.attrs["truncated"]


@needs_db
def test_the_row_cap_keeps_the_query_order():
    df, _ = agent.execute_sql(
        "SELECT range AS x FROM range(100) ORDER BY x DESC", max_rows=3
    )
    assert df["x"].tolist() == [99, 98, 97]


@needs_db
def test_a_page_and_a_query_can_have_the_database_open_at_once():
    con = agent.connect()
    try:
        df, err = agent.execute_sql("SELECT 1 AS one")
        assert err is None
        assert con.execute("SELECT count(*) FROM v_facility").fetchall()[0][0] > 0
    finally:
        con.close()


# ----------------------------------------------- one question, one log
def test_each_question_keeps_its_own_query_log():
    # Two people asking at once on a hosted copy must not see each other's SQL.
    mine, theirs = [], []
    run_sql = agent.make_tools(mine)[0]
    agent.make_tools(theirs)
    run_sql.call({"query": "DROP VIEW v_facility"})
    assert len(mine) == 1 and theirs == []
    assert mine[0]["sql"] == "DROP VIEW v_facility" and mine[0]["error"]
