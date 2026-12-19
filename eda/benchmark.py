#!/usr/bin/env python
"""
Measure a build against counts and pairings the matcher never saw.

    .venv/bin/python eda/benchmark.py            every build found, side by side
    .venv/bin/python eda/benchmark.py v2 v3

The review sample (eda/er_review_sample_*.csv) is drawn from pairs the matcher
scored, so it can say whether an accepted merge was right and cannot say what was
never considered. v2 looked sound by that measure while listing 1,997 PHCs in a
state the CAG audited at 776. These three measures come from outside the matcher:

    audited counts   the CAG performance audits count the public facilities of
                     Chhattisgarh, Odisha and Tamil Nadu (eda/reference/cag/)
    the PHC file     one source is itself a roster of PHCs, one row each
    named pairs      two records from different sources, in one district and
                     tier, sharing a name that each source uses once there, are
                     one facility whatever their coordinates say

They measure missed merges. None of them measures a false merge: a list can
match an audited count and still have joined the wrong two rows. Only labelled
pairs can show that.
"""

import os
import sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import resolve as R  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, "eda", "reference", "cag")
BUILDS = ("v2", "v3")
MIN_NAME = 5  # letters: a shorter name recurs too often to identify a facility

# Where each audited count is printed. A roster is an appendix that lists every
# facility of that kind in the State, one row each; the others are district
# tables whose rows are summed.
ROSTER = "roster"
AUDITED = [
    ("CHHATTISGARH", "PHC", ROSTER, None),  # Appendix 2.3
    ("CHHATTISGARH", "CHC", ROSTER, None),  # Appendix 2.2
    ("CHHATTISGARH", "DISTRICT_HOSPITAL", ROSTER, None),  # Appendix 2.1
    ("ODISHA", "SUB_CENTRE", "OD-A3.1", "sc.functional"),
    ("ODISHA", "PHC", "OD-A3.1", "phc.functional"),
    ("ODISHA", "CHC", "OD-A3.1", "chc.functional"),
    ("ODISHA", "DISTRICT_HOSPITAL", ROSTER, None),  # Appendix 2.2
    ("TAMIL NADU", "PHC", "TN-A5.1", "phc_total.available"),
    ("TAMIL NADU", "DISTRICT_HOSPITAL", ROSTER, None),  # Appendix 5.5
]


_PLURAL = {
    "SUB_CENTRE": "sub-centres",
    "PHC": "PHCs",
    "CHC": "CHCs",
    "DISTRICT_HOSPITAL": "district hospitals",
}


def audited(ref=REF):
    """The audited number of facilities for each state and tier the CAG counted."""
    ents = pd.read_csv(os.path.join(ref, "entities.csv"), dtype=str)
    vals = pd.read_csv(os.path.join(ref, "values.csv"), dtype=str)
    vals["value"] = pd.to_numeric(vals["value"], errors="coerce")
    rows = []
    for state, ftype, table, indicator in AUDITED:
        if table == ROSTER:
            n = ((ents["state"] == state) & (ents["entity_type"] == ftype)).sum()
        else:
            n = vals.loc[
                (vals["table_id"] == table) & (vals["indicator"] == indicator), "value"
            ].sum()
        rows.append((state, ftype, int(n)))
    return pd.DataFrame(rows, columns=["state", "facility_type", "audited"])


def against_audit(facilities, audit):
    """How many facilities of each audited state and tier the build lists."""
    listed = facilities.groupby(["state", "facility_type"]).size().rename("listed")
    out = audit.join(listed, on=["state", "facility_type"])
    out["listed"] = out["listed"].fillna(0).astype(int)
    out["ratio"] = (out["listed"] / out["audited"]).round(2)
    return out


def name_identified(records):
    """Record pairs that a name alone says are one facility, and whether they merged.

    The criterion ignores distance on purpose: it is what shows how far apart two
    sources place the same facility. The CHC file is a cut of PMGSY with the same
    coordinates, so that pair of sources always merges and is left out.
    """
    r = records[
        records["lgd_district_code"].notna()
        & (records["name_core"].fillna("").str.len() >= MIN_NAME)
    ]
    place = ["lgd_district_code", "facility_type", "name_core"]
    once = r[
        r.groupby(["source_dataset"] + place)["facility_uid"].transform("size") == 1
    ]
    p = once.merge(once, on=place, suffixes=("_a", "_b"))
    p = p[p["source_dataset_a"] < p["source_dataset_b"]]
    p = p[~((p["source_dataset_a"] == "CHC") & (p["source_dataset_b"] == "PMGSY"))]
    km = R.haversine(
        p["latitude_a"].values.astype(float),
        p["longitude_a"].values.astype(float),
        p["latitude_b"].values.astype(float),
        p["longitude_b"].values.astype(float),
    )
    both = p["geo_trust_a"].astype(bool).values & p["geo_trust_b"].astype(bool).values
    return pd.DataFrame(
        {
            "facility_type": p["facility_type"].values,
            "source_a": p["source_dataset_a"].values,
            "source_b": p["source_dataset_b"].values,
            "merged": (p["facility_uid_a"] == p["facility_uid_b"]).values,
            "km": np.where(both, km, np.nan),
        }
    )


def _pct(part, whole):
    return f"{100 * part / whole:.1f}%" if whole else "n/a"


def _read_only(db):
    return duckdb.connect(db, read_only=True)


def measures(db, connect=_read_only):
    """Every measure for one build, as (label, value) in print order.

    `connect(db)` opens the database. The dashboard passes its own, because
    DuckDB refuses a second connection to an open file with other settings.
    """
    con = connect(db)
    fac = con.execute(
        "SELECT facility_uid, state, facility_type, sources FROM v_facility"
    ).df()
    rec = con.execute("""
        SELECT source_dataset, lgd_district_code, facility_type, name_core,
               facility_uid, latitude, longitude, geo_trust
        FROM v_source_record
    """).df()
    con.close()

    out = [("Facilities", f"{len(fac):,}")]
    for row in against_audit(fac, audited()).itertuples():
        label = (
            f"{row.state.title()} {_PLURAL[row.facility_type]}, "
            f"audited {row.audited:,}"
        )
        out.append((label, f"{row.listed:,}  ({row.ratio:.2f}x)"))

    phc_rows = rec[(rec["source_dataset"] == "PHC") & (rec["facility_type"] == "PHC")]
    n_sources = rec.groupby("facility_uid")["source_dataset"].nunique()
    joined = phc_rows["facility_uid"].map(n_sources) > 1
    listed_phc = int((fac["facility_type"] == "PHC").sum())
    out.append(("PHC-file rows typed as PHCs", f"{len(phc_rows):,}"))
    out.append(
        ("PHCs nationally", f"{listed_phc:,}  ({listed_phc / len(phc_rows):.2f}x)")
    )
    out.append(
        ("PHC-file rows joined to another source", _pct(joined.sum(), len(joined)))
    )

    p = name_identified(rec)
    out.append(("Named pairs", f"{len(p):,}"))
    out.append(("  merged", _pct(p["merged"].sum(), len(p))))
    bands = [
        ("  merged, points within 150 m", p["km"] <= 0.15),
        ("  merged, 150 m to 1.5 km", (p["km"] > 0.15) & (p["km"] <= 1.5)),
        ("  merged, 1.5 to 20 km", (p["km"] > 1.5) & (p["km"] <= 20)),
        ("  merged, beyond 20 km", p["km"] > 20),
        ("  merged, a point not trusted", p["km"].isna()),
    ]
    for label, mask in bands:
        out.append(
            (
                label,
                f"{_pct(p.loc[mask, 'merged'].sum(), mask.sum())} of {mask.sum():,}",
            )
        )
    return out


if __name__ == "__main__":
    wanted = sys.argv[1:] or [
        v
        for v in BUILDS
        if os.path.exists(os.path.join(ROOT, "db", f"facilities_{v}.duckdb"))
    ]
    table = {}
    for v in wanted:
        db = os.path.join(ROOT, "db", f"facilities_{v}.duckdb")
        if not os.path.exists(db):
            sys.exit(f"no database for {v!r} at {db}")
        table[v] = dict(measures(db))
    print(pd.DataFrame(table).to_string())
