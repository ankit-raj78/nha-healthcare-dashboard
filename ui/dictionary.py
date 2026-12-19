"""Data dictionary: every view, every column, how full it is, and how to read it."""

import streamlit as st

import agent
from ui import common as C

st.title("Data dictionary")
st.markdown(
    "Five read-only views. `v_facility` has one row per facility; "
    "`v_source_record` one row per record a source listed, with `facility_uid` "
    "saying which facility it was joined to. The three `v_cag_*` views hold the CAG "
    "audit tables. *Filled* is the share of rows with a value; empty text counts "
    "as no value."
)


@st.cache_data(show_spinner="Profiling the columns…")
def profile(view):
    cols = C.query(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_name = ? ORDER BY ordinal_position",
        (view,),
    )
    names = cols["column_name"].tolist()
    parts = ["count(*) AS n_rows"]
    for i, (c, kind) in enumerate(zip(names, cols["data_type"])):
        q = '"' + c.replace('"', '""') + '"'
        # 61% of the PHC file is named only 'primary health center', which
        # leaves name_core as '': text that says nothing is not a value.
        value = f"nullif(trim({q}), '')" if kind == "VARCHAR" else q
        parts += [
            f"count({value}) AS f_{i}",
            f"count(DISTINCT {value}) AS d_{i}",
            f"CAST(any_value({value}) AS VARCHAR) AS e_{i}",
        ]
    stats = C.query(f"SELECT {', '.join(parts)} FROM {view}").iloc[0]
    n = int(stats["n_rows"]) or 1
    cols["filled"] = [stats[f"f_{i}"] / n for i in range(len(names))]
    cols["distinct"] = [int(stats[f"d_{i}"]) for i in range(len(names))]
    cols["example"] = [stats[f"e_{i}"] for i in range(len(names))]
    return cols.rename(columns={"column_name": "column", "data_type": "type"}), n


tabs = st.tabs([f"`{v}`" for v in agent.VIEWS])
for tab, view in zip(tabs, agent.VIEWS):
    with tab:
        table, n = profile(view)
        st.caption(f"{n:,} rows")
        st.dataframe(
            table,
            hide_index=True,
            width="stretch",
            height=C.fit_height(len(table)),
            column_config={
                "filled": st.column_config.ProgressColumn(
                    format="percent", min_value=0, max_value=1
                ),
            },
        )

st.subheader("How to read the data")
st.markdown(
    "The guide below is what the *Ask* page's model reads before it writes a query. "
    "It lists each column's meaning, the traps that make a naive count wrong, and "
    "worked examples, which also run on the *SQL* page."
)
with st.expander("The schema card", expanded=False):
    st.markdown(agent.SCHEMA_CARD)
