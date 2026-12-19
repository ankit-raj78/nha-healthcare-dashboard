"""Overview: what the database is, where it comes from, and what it cannot say."""

import streamlit as st

from ui import common as C

st.title("Indian health facility database")
st.markdown(
    "Nine government lists of health facilities, harmonized into one table and "
    "joined so that a facility several lists name appears once. Every number on "
    "these pages is computed by the database. Start with *Known limits* below "
    "before relying on a count."
)

k = C.query("""
    SELECT (SELECT count(*) FROM v_facility) AS facilities,
           (SELECT count(*) FROM v_source_record) AS records,
           (SELECT count(DISTINCT source_dataset) FROM v_source_record) AS sources,
           (SELECT count(*) FROM v_facility WHERE n_sources > 1) AS multi,
           (SELECT count(DISTINCT lgd_district_code) FROM v_facility) AS districts
""").iloc[0]
cols = st.columns(5)
cols[0].metric("Facilities", f"{int(k.facilities):,}")
cols[1].metric("Source records", f"{int(k.records):,}")
cols[2].metric("Sources", f"{int(k.sources)}")
cols[3].metric("Listed by 2+ sources", f"{int(k.multi):,}")
cols[4].metric("LGD districts", f"{int(k.districts):,}")

st.subheader("Where the facilities come from")
sources = C.query("""
    SELECT source_dataset AS source, count(*) AS records,
           count(DISTINCT facility_uid) AS facilities,
           -- PMGSY writes its date '01-Apr-21'; the rest are ISO dates
           coalesce(strftime(try_strptime(min(source_snapshot_date), '%d-%b-%y'), '%Y-%m-%d'),
                    min(source_snapshot_date)) AS snapshot
    FROM v_source_record GROUP BY 1 ORDER BY 2 DESC
""")
sources["what it is"] = sources["source"].map(C.SOURCES)
st.dataframe(
    sources,
    hide_index=True,
    width="stretch",
    column_config={
        "records": st.column_config.NumberColumn(format="localized"),
        "facilities": st.column_config.NumberColumn(
            format="localized", help="Facilities this source contributes a record to"
        ),
        "snapshot": st.column_config.TextColumn(help="As dated by the source file"),
        "what it is": st.column_config.TextColumn(width="large"),
    },
)

left, right = st.columns(2)
with left:
    st.subheader("Facilities by state")
    by_state = C.query(
        "SELECT state, count(*) AS facilities FROM v_facility GROUP BY 1"
    )
    C.ranked_bars(
        by_state, "state", "facilities", label_title="State", value_title="Facilities"
    )
with right:
    st.subheader("Facilities by type")
    by_type = C.query(
        "SELECT facility_type, count(*) AS facilities FROM v_facility GROUP BY 1"
    )
    C.ranked_bars(
        by_type,
        "facility_type",
        "facilities",
        label_title="Type",
        value_title="Facilities",
    )

st.subheader("Which source covers which state")
st.markdown(
    "Records per source and state. NHA, for example, has none for West Bengal, "
    "so the state's private facilities and sub-centres are largely missing."
)
coverage = C.query("""
    SELECT s.state, src.source, coalesce(c.records, 0) AS records
    FROM (SELECT DISTINCT state FROM v_source_record) s
    CROSS JOIN (SELECT DISTINCT source_dataset AS source FROM v_source_record) src
    LEFT JOIN (SELECT state, source_dataset AS source, count(*) AS records
               FROM v_source_record GROUP BY 1, 2) c USING (state, source)
""")
C.heatmap(
    coverage,
    "state",
    "source",
    "records",
    row_title="State",
    col_title="Source",
    value_title="Records",
)

st.subheader("Known limits")
st.markdown(C.LIMITS)

st.subheader("Get the data")
st.markdown(f"""
- **Any filtered list** downloads as CSV from *Explore facilities*, and any query
  result from *SQL*.
- **The whole database** is a DuckDB file. `python data_release.py` downloads it
  ([releases]({C.RELEASES_URL})); the [contributor guide]({C.DOCS_URL}/CONTRIBUTING.md)
  explains the builds.
- **How it was made**: [merge report]({C.DOCS_URL}/eda/04_MERGE_REPORT.md),
  [gap register]({C.DOCS_URL}/eda/03_GAP_REGISTER.md), and a profile of each
  source under [eda/]({C.REPO_URL}/tree/main/eda).
""")
