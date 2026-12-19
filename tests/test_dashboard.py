"""The researcher dashboard: its query helpers, and every page rendered headless.

The page tests need the database and skip without it (CI). Run them locally
after `python data_release.py` or a build.
"""

import os

import pytest

import agent
from ui import filters

needs_db = pytest.mark.skipif(not os.path.exists(agent.DB), reason="database not built")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ----------------------------------------------------- worked examples
def test_the_schema_cards_worked_examples_are_found():
    examples = agent.worked_examples()
    assert len(examples) >= 10
    assert examples[0] == (
        "How many facilities in Bihar?",
        "SELECT count(*) FROM v_facility WHERE state = 'BIHAR';",
    )


def test_an_example_with_placeholders_is_not_offered():
    assert not any("{" in sql for _, sql in agent.worked_examples())


def test_every_worked_example_is_a_single_read():
    for question, sql in agent.worked_examples():
        assert agent.check_sql(sql) is None, question


@needs_db
def test_every_worked_example_runs():
    # The SQL page offers these, and the agent learns from them: a broken one
    # teaches the model a column that does not exist.
    for question, sql in agent.worked_examples():
        df, err = agent.execute_sql(sql)
        assert err is None, f"{question}: {err}"


# ---------------------------------------------------- explore filters
def test_no_filter_selects_everything():
    assert filters.facility_filter() == ("TRUE", [])


def test_a_state_filter_is_a_parameter_not_text_in_the_query():
    where, params = filters.facility_filter(state="TAMIL NADU")
    assert where == "state = ?" and params == ["TAMIL NADU"]


def test_filters_combine_with_and():
    where, params = filters.facility_filter(
        state="BIHAR", district="PATNA", types=["PHC", "CHC"], ownerships=["GOVERNMENT"]
    )
    assert where == (
        "state = ? AND district = ? AND facility_type IN (?, ?) AND ownership IN (?)"
    )
    assert params == ["BIHAR", "PATNA", "PHC", "CHC", "GOVERNMENT"]


def test_a_name_search_ignores_case_and_matches_inside_the_name():
    where, params = filters.facility_filter(name="devamatha")
    assert where == "name ILIKE ? ESCAPE '\\'" and params == ["%devamatha%"]


def test_a_name_search_treats_percent_and_underscore_as_text():
    _, params = filters.facility_filter(name="100%_care")
    assert params == ["%100\\%\\_care%"]


def test_a_source_filter_matches_any_of_the_sources_listed():
    where, params = filters.facility_filter(sources=["PHC", "NHA"])
    assert where == "list_has_any(string_split(sources, ','), ?)"
    assert params == [["PHC", "NHA"]]


def test_multi_source_only():
    assert filters.facility_filter(multi_source=True) == ("n_sources > 1", [])


@needs_db
def test_filtered_counts_agree_with_the_database():
    where, params = filters.facility_filter(
        state="CHHATTISGARH", types=["PHC"], sources=["PHC"]
    )
    con = agent.connect()
    try:
        got = con.execute(
            f"SELECT count(*) FROM v_facility WHERE {where}", params
        ).fetchall()[0][0]
        want = con.execute(
            "SELECT count(*) FROM v_facility WHERE state = 'CHHATTISGARH' "
            "AND facility_type = 'PHC' AND sources LIKE '%PHC%' "
            "AND regexp_matches(sources, '(^|,)PHC(,|$)')"
        ).fetchall()[0][0]
    finally:
        con.close()
    assert got == want > 0


# ---------------------------------------------------------------- pages
def _app():
    from streamlit.testing.v1 import AppTest

    return AppTest.from_file(os.path.join(ROOT, "dashboard.py"), default_timeout=60)


def _open(page):
    at = _app()
    at.run()
    if page:
        at.switch_page(page)
        at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


@needs_db
def test_the_overview_opens_and_states_the_facility_count():
    at = _open(None)
    con = agent.connect()
    try:
        n = con.execute("SELECT count(*) FROM v_facility").fetchall()[0][0]
    finally:
        con.close()
    assert any(m.value == f"{n:,}" for m in at.metric)


@needs_db
def test_exploring_one_state_narrows_the_list():
    at = _open("ui/explore.py")
    everyone = at.metric[0].value
    at.selectbox(key="state").select("GOA").run()
    assert not at.exception
    assert at.metric[0].value != everyone


@needs_db
def test_the_data_dictionary_lists_the_facility_columns():
    at = _open("ui/dictionary.py")
    frames = [df.value for df in at.dataframe]
    assert any("facility_uid" in df["column"].tolist() for df in frames)


@needs_db
def test_the_quality_page_compares_the_list_with_the_audit():
    at = _open("ui/quality.py")
    table = at.dataframe[0].value
    assert any("audited 776" in label for label in table.index)


@needs_db
def test_the_sql_page_runs_a_query():
    at = _open("ui/sql.py")
    at.text_area(key="sql").input("SELECT state, count(*) n FROM v_facility GROUP BY 1")
    at.button(key="run").click().run()
    assert not at.exception
    assert len(at.dataframe[0].value) == 36


@needs_db
def test_the_sql_page_reports_a_refused_query():
    at = _open("ui/sql.py")
    at.text_area(key="sql").input("DROP VIEW v_facility")
    at.button(key="run").click().run()
    assert any("read-only" in e.value for e in at.error)


@needs_db
def test_asking_without_a_key_says_how_to_get_an_answer(monkeypatch, tmp_path):
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))  # no `ant auth login` profile either
    at = _open("ui/ask.py")
    assert not at.chat_input
    assert any("SQL page" in i.value for i in at.info)
