"""SQL: run read-only queries against the database directly."""

import streamlit as st

import agent
from ui import common as C

OWN = "(write your own)"
START = """SELECT state, count(*) AS facilities
FROM v_facility
GROUP BY state
ORDER BY facilities DESC"""

st.title("SQL")
st.markdown(
    "Query the views on the *Data dictionary* page with DuckDB SQL. One `SELECT` "
    f"at a time; it is stopped after {agent.TIMEOUT_S:g} seconds and returns at "
    f"most {agent.MAX_ROWS:,} rows. The connection is read-only and reaches "
    "nothing but this database."
)

examples = dict(agent.worked_examples())
st.session_state.setdefault("sql", START)


def use_example():
    choice = st.session_state["example"]
    if choice != OWN:
        st.session_state["sql"] = examples[choice]


st.selectbox(
    "Start from an example",
    [OWN] + list(examples),
    key="example",
    on_change=use_example,
)
sql = st.text_area("Query", key="sql", height=200)
if st.button("Run", key="run", type="primary"):
    with st.spinner("Running…"):
        st.session_state["sql_result"] = agent.execute_sql(sql)

if "sql_result" in st.session_state:
    df, err = st.session_state["sql_result"]
    if err:
        st.error(f"The query was not run: {err}")
    else:
        C.show_result(df, "query")

with st.expander("Views and their columns"):
    columns = C.query("""
        SELECT table_name AS view, string_agg(column_name, ', ' ORDER BY ordinal_position) AS columns
        FROM information_schema.columns WHERE table_name LIKE 'v\\_%' ESCAPE '\\'
        GROUP BY 1 ORDER BY 1
    """)
    for view, cols in columns.itertuples(index=False):
        st.markdown(f"**`{view}`**: {cols}")
