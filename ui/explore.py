"""Explore: filter the facility list, see it on a map, open one facility's sources."""

import streamlit as st

from ui import common as C
from ui.filters import facility_filter

TABLE_ROWS = 2_000
MAP_POINTS = 20_000
DOWNLOAD_ROWS = 50_000
ALL = "All"

st.title("Explore facilities")

states = C.query("SELECT DISTINCT state FROM v_facility ORDER BY 1")["state"].tolist()
types = C.query(
    "SELECT facility_type FROM v_facility GROUP BY 1 ORDER BY count(*) DESC"
)["facility_type"].tolist()
ownerships = C.query(
    "SELECT ownership FROM v_facility GROUP BY 1 ORDER BY count(*) DESC"
)["ownership"].tolist()
sources = list(C.SOURCES)

row = st.columns([2, 2, 3, 3])
state = row[0].selectbox("State", [ALL] + states, key="state")
districts = (
    C.query(
        "SELECT DISTINCT district FROM v_facility WHERE state = ? AND district IS NOT NULL "
        "ORDER BY 1",
        (state,),
    )["district"].tolist()
    if state != ALL
    else []
)
district = row[1].selectbox(
    "District", [ALL] + districts, key="district", disabled=state == ALL
)
chosen_types = row[2].multiselect("Facility type", types, key="types")
chosen_owners = row[3].multiselect("Ownership", ownerships, key="ownerships")
row = st.columns([3, 3, 2])
name = row[0].text_input("Name contains", key="name")
chosen_sources = row[1].multiselect(
    "Listed by", sources, key="sources", help="Facilities any of these sources lists"
)
row[2].write("")
multi = row[2].toggle("Only facilities 2+ sources list", key="multi")

where, params = facility_filter(
    state=None if state == ALL else state,
    district=None if district == ALL else district,
    types=chosen_types,
    ownerships=chosen_owners,
    sources=chosen_sources,
    name=name,
    multi_source=multi,
)
params = tuple(params)
n = int(C.query(f"SELECT count(*) AS n FROM v_facility WHERE {where}", params)["n"][0])
st.metric("Facilities", f"{n:,}")

table_tab, map_tab = st.tabs(["Table", "Map"])
with table_tab:
    rows = C.query(
        f"""SELECT facility_uid, name, facility_type, ownership, state, district,
                   pincode, sources, n_sources
            FROM v_facility WHERE {where}
            ORDER BY state, district, name LIMIT {TABLE_ROWS}""",
        params,
    )
    if n > TABLE_ROWS:
        st.caption(
            f"The first {TABLE_ROWS:,} of {n:,}, by state, district and name. "
            "Narrow the filters to see the rest."
        )
    st.caption("Select a row to see which sources list that facility.")
    picked = st.dataframe(
        rows,
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        key="facility_table",
    )
with map_tab:
    points = C.query(
        f"""SELECT latitude, longitude FROM v_facility
            WHERE {where} AND geo_trust AND latitude IS NOT NULL
            LIMIT {MAP_POINTS}""",
        params,
    )
    st.caption(
        f"{len(points):,} facilities whose position passed the location checks"
        + (f", of {n:,}" if len(points) < n else "")
        + ". Positions that failed (shared or district-centre points) are left off."
    )
    if len(points):
        st.map(points, size=60, color=C.accent())

if 0 < n <= DOWNLOAD_ROWS:
    full = C.query(f"SELECT * FROM v_facility WHERE {where} ORDER BY 1", params)
    st.download_button(
        f"Download these {n:,} facilities as CSV (every column)",
        full.to_csv(index=False).encode(),
        file_name="facilities.csv",
        mime="text/csv",
    )
elif n:
    st.caption(
        f"Downloads stop at {DOWNLOAD_ROWS:,} rows. Narrow the filters, or get the "
        f"whole database from the [releases]({C.RELEASES_URL})."
    )

selected = picked.selection.rows if picked is not None else []
if selected:
    uid = rows.iloc[selected[0]]["facility_uid"]
    facility = C.query("SELECT * FROM v_facility WHERE facility_uid = ?", (uid,)).iloc[
        0
    ]
    st.divider()
    st.subheader(facility["name"])
    st.caption(
        f"{uid} · {facility['facility_type']} · {facility['ownership']} · "
        f"{facility['district']}, {facility['state']}"
    )
    st.markdown("**How each source lists it**")
    st.dataframe(
        C.query(
            """SELECT source_dataset AS source, source_facility_id, name AS name_in_source,
                      facility_type_raw AS type_in_source, district_raw AS district_in_source,
                      address, latitude, longitude, geo_trust, source_snapshot_date
               FROM v_source_record WHERE facility_uid = ? ORDER BY source""",
            (uid,),
        ),
        hide_index=True,
        width="stretch",
    )
    audit = C.query(
        """SELECT table_label, table_title, period, indicator, value_text, pdf_page
           FROM v_cag_facility WHERE facility_uid = ? ORDER BY table_label, indicator""",
        (uid,),
    )
    if len(audit):
        st.markdown(
            "**What the CAG audit recorded for it** (linked by name; not checked by hand)"
        )
        st.dataframe(audit, hide_index=True, width="stretch")
    with st.expander("Every column"):
        st.dataframe(facility.astype(str).rename("value").to_frame(), width="stretch")
