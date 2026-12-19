#!/usr/bin/env python
"""
Export the merged dataset to flat files.

The database is the deliverable; these are convenience copies for tools that
cannot read DuckDB. They are regenerated, never edited — edit the pipeline and
re-export.

    exports/facilities_merged.csv       317,625 rows, one per facility
    exports/facilities_merged.parquet   same, typed and ~5x smaller
    exports/source_record_map.csv       341,720 rows, record_uid -> facility_uid
    exports/dim_*.csv                   the vocabulary mappings, for review
    exports/uid_crosswalk_v1_to_v2.csv  every v1 facility_uid -> its v2 id
    exports/facility_specialty.csv      one row per facility and specialty
    exports/dim_specialty.csv           the specialty codebook, with evidence

Run:  .venv/bin/python eda/export.py        v2 -> exports/
      .venv/bin/python eda/export.py v1     v1 -> exports/v1/
      .venv/bin/python eda/export.py v3     v3 -> exports/v3/

Only the current build writes into exports/ itself. v3 is built beside v2 and
goes to exports/v3/, with uid_crosswalk_v2_to_v3.csv mapping each v2 id that
merged into another; changing CURRENT below is what would switch the map to it.

exports/facilities_merged.csv is the facility list IndoHealMap is built from. It
has been the v2 build since 2026-12-16. The v1 list it replaced is kept in
exports/v1/ so that anything still keyed on a v1 facility_uid can be read
against uid_crosswalk_v1_to_v2.csv, and so the switch can be undone by copying
those files back.
"""

import os
import sys

import duckdb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CURRENT = "v2"  # the build the map and the agent read
VERSION = sys.argv[1] if len(sys.argv) > 1 else CURRENT
PREVIOUS = {"v2": "v1", "v3": "v2"}  # the build each one inherits its ids from
if VERSION not in ("v1", *PREVIOUS):
    sys.exit(f"unknown version {VERSION!r}: use v1, v2 or v3")
DB = os.path.join(ROOT, "db", f"facilities_{VERSION}.duckdb")
OUT = (
    os.path.join(ROOT, "exports")
    if VERSION == CURRENT
    else os.path.join(ROOT, "exports", VERSION)
)

os.makedirs(OUT, exist_ok=True)
con = duckdb.connect(DB, read_only=True)


def dump(query, name, fmt="csv"):
    path = os.path.join(OUT, f"{name}.{fmt}")
    opts = (
        "(HEADER, DELIMITER ',')"
        if fmt == "csv"
        else "(FORMAT parquet, COMPRESSION zstd)"
    )
    con.execute(f"COPY ({query}) TO '{path}' {opts}")
    n = con.execute(f"SELECT count(*) FROM ({query})").fetchall()[0][0]
    print(f"  {n:>9,} rows  {os.path.getsize(path) / 1e6:>7.1f} MB  {path}")


print(f"exporting from {DB}")
dump("SELECT * FROM v_facility ORDER BY state, district, name", "facilities_merged")
dump(
    "SELECT * FROM v_facility ORDER BY state, district, name",
    "facilities_merged",
    "parquet",
)
dump(
    """SELECT record_uid, facility_uid, source_dataset, source_facility_id,
               name AS source_name, facility_type, district, latitude, longitude
        FROM v_source_record ORDER BY facility_uid""",
    "source_record_map",
)
dump(
    "SELECT * FROM dim_district ORDER BY state_norm, "
    + ("district_canon" if VERSION == "v1" else "district")
    + ", n_records DESC",
    "dim_district",
)
dump("SELECT * FROM dim_facility_type ORDER BY n_records DESC", "dim_facility_type")
dump("SELECT * FROM dim_ownership ORDER BY n_records DESC", "dim_ownership")
dump(
    """SELECT * FROM match_pair ORDER BY match_rule, facility_uid""",
    "match_pairs_audit",
)
if VERSION in PREVIOUS:
    dump(
        "SELECT * FROM uid_crosswalk ORDER BY prev_facility_uid, n_records DESC",
        f"uid_crosswalk_{PREVIOUS[VERSION]}_to_{VERSION}",
    )
    dump("SELECT * FROM facility_specialty ORDER BY facility_uid", "facility_specialty")
    dump("SELECT * FROM dim_specialty", "dim_specialty")
con.close()
