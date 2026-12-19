"""Pieces every dashboard page shares: queries, charts, and what the data is."""

import os

import altair as alt
import pandas as pd
import streamlit as st

import agent

REPO_URL = "https://github.com/ankit-raj78/nha-healthcare-dashboard"
DOCS_URL = f"{REPO_URL}/blob/main"
RELEASES_URL = f"{REPO_URL}/releases"

# One line per source, taken from each source's profile in eda/<SOURCE>/PROFILE.md.
SOURCES = {
    "NHA": "National Health Authority facility register (the ABDM Health Facility "
    "Registry), public and private, with PM-JAY specialties added",
    "PHC": "National list of Primary Health Centres; most rows carry no place name",
    "PMGSY": "Health facilities that rural-road (PMGSY) surveyors recorded and "
    "GPS-located for each habitation",
    "PMJAY": "Hospitals empanelled under Ayushman Bharat PM-JAY, from an earlier "
    "enrichment pipeline",
    "NIN": "A hand-curated research extract of public facilities; a 5.4% slice of "
    "a larger register",
    "CDAC_BB": "Blood banks and blood storage units from the e-RaktKosh portal (C-DAC)",
    "CHC": "National list of Community Health Centres",
    "CGHS": "Facilities empanelled under the Central Government Health Scheme",
    "NHP": "National Health Portal directory; in practice a register of medical colleges",
}

LIMITS = """
- **No person has checked the matching.** Records from different sources were
  joined into facilities by rules. A model reviewed samples; no one has labelled
  pairs, so there is no precision figure.
- **Public tiers are over-counted.** Where several sources list the same PHCs
  and CHCs they are often still separate rows: Chhattisgarh has 776 PHCs by the
  CAG audit and about 2,000 here. See *Data quality*.
- **Coverage is uneven by state.** NHA, the main source of private facilities
  and sub-centres, has no rows for West Bengal and nine for Odisha. A low count
  can mean missing data, not missing facilities.
- **Districts are LGD districts**, assigned without boundary polygons. About
  1,700 records in districts that were later split or abolished are placed
  approximately.
- **Specialties are insurance empanelment packages** (PM-JAY, CGHS), present for
  6.5% of facilities. They are not a list of services.
- **Bed counts** are almost empty (0.1%), except in the CAG audit tables.
- **CAG audit data** covers four states and public facilities only, and is tied
  to facilities by name.
"""


@st.cache_data(show_spinner=False)
def query(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Run one of the dashboard's own queries. Visitors' SQL goes through agent.execute_sql."""
    con = agent.connect()
    try:
        return con.execute(sql, list(params)).df()
    finally:
        con.close()


# ------------------------------------------------------------------ colour
# One blue from the dataviz reference palette for every mark. Nothing here
# depends on the light or dark theme: the browser's colour scheme and the app's
# theme can disagree, and a chart that guessed wrong drew empty cells near-black
# on a light page. Shade comes from opacity instead, so a faint cell always
# fades toward whatever the background is.
ACCENT = "#257de0"
_NEUTRAL = "#888888"


def accent():
    return ACCENT


# Axis ticks in full under 10,000 and compact above it: 0, 5,000, 10K, 20K.
_COMPACT = (
    "datum.value >= 10000 ? format(datum.value / 1000, ',') + 'K' "
    ": format(datum.value, ',')"
)


def ranked_bars(df, label, value, *, label_title, value_title):
    """One bar per row, longest first, in one colour; a table view under it."""
    chart = (
        alt.Chart(df)
        .mark_bar(cornerRadiusEnd=4, size=14, color=accent())
        .encode(
            y=alt.Y(f"{label}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260)),
            x=alt.X(
                f"{value}:Q",
                title=value_title,
                axis=alt.Axis(tickCount=5, labelExpr=_COMPACT),
            ),
            tooltip=[
                alt.Tooltip(f"{label}:N", title=label_title),
                alt.Tooltip(f"{value}:Q", title=value_title, format=","),
            ],
        )
        .properties(height=alt.Step(22))
    )
    st.altair_chart(chart, width="stretch")
    with st.expander("As a table"):
        st.dataframe(
            df[[label, value]].rename(columns={label: label_title, value: value_title}),
            hide_index=True,
            width="stretch",
        )


def heatmap(df, row, col, value, *, row_title, col_title, value_title):
    """A grid of counts: darker is more, on a log scale; an empty cell shows a dash."""
    row_order = df.groupby(row)[value].sum().sort_values(ascending=False).index.tolist()
    col_order = df.groupby(col)[value].sum().sort_values(ascending=False).index.tolist()
    tooltip = [
        alt.Tooltip(f"{row}:N", title=row_title),
        alt.Tooltip(f"{col}:N", title=col_title),
        alt.Tooltip(f"{value}:Q", title=value_title, format=","),
    ]
    # Band padding leaves a real gap between cells, in the page's own colour.
    base = alt.Chart(df).encode(
        y=alt.Y(
            f"{row}:N",
            sort=row_order,
            title=None,
            scale=alt.Scale(paddingInner=0.1),
            axis=alt.Axis(labelOverlap=False, labelLimit=260),
        ),
        x=alt.X(
            f"{col}:N",
            sort=col_order,
            title=None,
            scale=alt.Scale(paddingInner=0.06),
            axis=alt.Axis(orient="top", labelAngle=0, labelOverlap=False),
        ),
        tooltip=tooltip,
    )
    empty_rows = base.transform_filter(f"datum.{value} == 0")
    empty = empty_rows.mark_rect(color=_NEUTRAL, opacity=0.12, cornerRadius=2)
    dash = empty_rows.mark_text(text="–", color=_NEUTRAL, fontSize=12)
    filled = (
        base.transform_filter(f"datum.{value} > 0")
        .mark_rect(color=ACCENT, cornerRadius=2)
        .encode(
            opacity=alt.Opacity(
                f"{value}:Q",
                scale=alt.Scale(type="log", range=[0.18, 1]),
                legend=alt.Legend(
                    title=f"{value_title} (log scale)", labelExpr=_COMPACT
                ),
            )
        )
    )
    st.altair_chart(
        (empty + dash + filled).properties(height=alt.Step(20)), width="stretch"
    )
    st.caption("A dash marks a source with no records for that state.")
    with st.expander("As a table"):
        st.dataframe(
            df.pivot_table(index=row, columns=col, values=value, fill_value=0)
            .reindex(index=row_order, columns=col_order)
            .astype(int),
            width="stretch",
        )


def fit_height(rows):
    """A table height that shows `rows` rows without a scrollbar."""
    return 38 + 35 * rows


def anthropic_key_available():
    """Whether the Ask page can call the model: a key in the environment, in
    Streamlit secrets, or an `ant auth login` profile on this machine."""
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    try:
        key = st.secrets.get("ANTHROPIC_API_KEY")
    except Exception:
        key = None
    if key:
        os.environ["ANTHROPIC_API_KEY"] = key
        return True
    return os.path.isdir(os.path.expanduser("~/.config/anthropic"))


def show_result(df, key):
    """A query result: the rows, a map when they have coordinates, a download."""
    if df.attrs.get("truncated"):
        st.caption(f"Showing the first {len(df):,} rows; the query returned more.")
    else:
        st.caption(f"{len(df):,} rows.")
    st.dataframe(df, width="stretch", hide_index=True)
    lower = {c.lower(): c for c in df.columns}
    if {"latitude", "longitude"} <= set(lower) and len(df):
        points = df[[lower["latitude"], lower["longitude"]]].dropna()
        points.columns = ["latitude", "longitude"]
        if len(points):
            with st.expander(f"On a map ({len(points):,} points)"):
                st.map(points.head(20_000), size=40, color=accent())
    st.download_button(
        "Download as CSV",
        df.to_csv(index=False).encode(),
        file_name=f"{key}.csv",
        mime="text/csv",
        key=f"download_{key}",
    )
