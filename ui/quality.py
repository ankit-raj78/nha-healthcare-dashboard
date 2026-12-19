"""Data quality: the list measured against counts its matcher never saw."""

import os

import pandas as pd
import streamlit as st

import agent
import benchmark
import data_release
from ui import common as C

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V3_DB = os.path.join(ROOT, "db", "facilities_v3.duckdb")

st.title("Data quality")
st.markdown(f"""
The facility list joins records from different sources into one row per
facility. A join can be **missed**, leaving one facility as several rows, or
**wrong**, merging two facilities into one. Each measure below comes from outside
the matcher:

- **Audited counts.** The CAG performance audits of Chhattisgarh, Odisha and
  Tamil Nadu count their public facilities. A listed count far above an audited
  one means missed joins; far below means a source does not cover that tier.
- **The PHC file** is itself a roster of PHCs, one row each.
- **Named pairs** are two records from different sources, in one district and
  tier, sharing a name each source uses once there. They are almost certainly
  one facility, so the share merged measures missed joins, by how far apart the
  two sources put it.

None of these can show a **wrong** join. Only a person labelling pairs can.
The [v3 checklist]({C.DOCS_URL}/eda/05_V3_CHECKLIST.md) explains each measure
and what is being done about it.
""")


@st.cache_data(show_spinner="Measuring…")
def measure(db):
    return dict(benchmark.measures(db, connect=agent.connect))


builds = {"v2 (current)": agent.DB}
if os.path.exists(V3_DB):
    builds["v3 (not yet current)"] = V3_DB
table = pd.DataFrame({name: measure(db) for name, db in builds.items()})
st.dataframe(table, width="stretch", height=C.fit_height(len(table)))

if not os.path.exists(V3_DB):
    try:
        has_v3 = "v3" in data_release.load_manifest()["builds"]
    except (FileNotFoundError, KeyError, ValueError):
        has_v3 = False
    st.caption(
        "v3 matches PHCs, CHCs and public hospitals across sources and roughly "
        "halves the over-count; it is built beside v2 while it is reviewed."
    )
    if has_v3 and st.button("Add v3 to the comparison (about 40 MB to download)"):
        with st.spinner("Downloading v3…"):
            data_release.ensure(["v3"])
        st.rerun()

st.subheader("Has a person checked the matches?")
sample = pd.read_csv(
    os.path.join(ROOT, "eda", "er_review_sample_v2.csv"),
    dtype=str,
    keep_default_na=False,
)
human = int((sample["label"].str.strip() != "").sum())
cols = st.columns(2)
cols[0].metric("Pairs in the review sample", f"{len(sample):,}")
cols[1].metric("Labelled by a person", f"{human:,}")
st.markdown(f"""
Not yet. A model labelled the sample, and its disagreements were used to find
weak rules; that is not a measurement. Labelling the `label` column of
`eda/er_review_sample_v2.csv` (`match`, `no` or `unsure`) is the most useful
contribution anyone can make to this dataset: see the
[contributor guide]({C.DOCS_URL}/CONTRIBUTING.md).
""")
