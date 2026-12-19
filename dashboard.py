#!/usr/bin/env python
"""
The researcher dashboard: what the facility database holds, and ways to query it.

    streamlit run dashboard.py        (or ./launch.sh)

Pages live in ui/. Overview, Explore, Data dictionary, Data quality and SQL work
without an API key; Ask needs ANTHROPIC_API_KEY. If the database is missing it is
downloaded from the published release (data_release.py), which is how a hosted
copy gets it.
"""

import os
import sys

import streamlit as st

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "eda"))  # benchmark.py, for Data quality

import agent  # noqa: E402
import data_release  # noqa: E402

st.set_page_config(
    page_title="Indian health facility database",
    page_icon=":material/local_hospital:",
    layout="wide",
)

if not os.path.exists(agent.DB):
    try:
        with st.spinner("Downloading the facility database (about 40 MB), once…"):
            data_release.ensure(["v2"])
    except Exception as e:
        st.error(f"The facility database is not here and could not be downloaded: {e}")
        st.markdown(
            "Get it with `python data_release.py`, or build it from the source CSVs "
            "(see CONTRIBUTING.md)."
        )
        st.stop()

pages = {
    "Understand": [
        st.Page(
            "ui/overview.py", title="Overview", icon=":material/home:", default=True
        ),
        st.Page(
            "ui/dictionary.py", title="Data dictionary", icon=":material/menu_book:"
        ),
        st.Page("ui/quality.py", title="Data quality", icon=":material/fact_check:"),
    ],
    "Query": [
        st.Page(
            "ui/explore.py",
            title="Explore facilities",
            icon=":material/travel_explore:",
        ),
        st.Page("ui/sql.py", title="SQL", icon=":material/terminal:"),
        st.Page("ui/ask.py", title="Ask in plain English", icon=":material/chat:"),
    ],
}

with st.sidebar:
    try:
        release = data_release.load_manifest().get("tag")
    except (FileNotFoundError, ValueError):
        release = None
    st.caption(
        "Database: **v2**, the current facility list"
        + (f" · release `{release}`" if release else "")
    )
    st.caption(
        "[Source code and documentation]"
        "(https://github.com/ankit-raj78/nha-healthcare-dashboard)"
    )

st.navigation(pages).run()
