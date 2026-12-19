#!/usr/bin/env python
"""
Load the extracted CAG tables into the facility database and tie them to it.

    .venv/bin/python eda/cag/load.py          the current build, v2
    .venv/bin/python eda/cag/load.py v3       another build -> exports/v3/cag/

Reads eda/reference/cag/*.csv (written by extract.py) and db/facilities_v2.duckdb.
Run it after every build_v2.py: the links are to facility rows, and a rebuild
replaces the database.

Adds to the database
    cag_report, cag_table, cag_entity, cag_value     the reference CSVs
    cag_facility_link   audit facility -> facility_uid, with how it was matched
    v_cag_facility      one row per facility_uid and audit value
    v_cag_district      one row per LGD district and audit value
    v_cag_entity        every audit district/facility, with its link count

and writes exports/cag/ for tools that cannot read DuckDB.
"""

import os
import sys

import duckdb
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cag import entities, link  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REF = os.path.join(ROOT, "eda", "reference", "cag")
DB = os.path.join(ROOT, "db", "facilities_v2.duckdb")
OUT = os.path.join(ROOT, "exports", "cag")

# Districts carved out of another since the facility sources were compiled. A
# facility row may still sit under the parent, and an audit table may too, so
# either is accepted as the other when matching names.
CARVED_OUT = {
    "CHHATTISGARH": [
        ("Bilaspur", "Gaurela-Pendra-Marwahi"),
        ("Korea", "Manendragarh-Chirmiri-Bharatpur(M C B)"),
        ("Janjgir-Champa", "Sakti"),
        ("Raigarh", "Sarangarh-Bilaigarh"),
        ("Balodabazar-Bhatapara", "Sarangarh-Bilaigarh"),
        ("Rajnandgaon", "Khairagarh-Chhuikhadan-Gandai"),
        ("Rajnandgaon", "Mohla-Manpur-Ambagarh Chouki"),
    ],
    "TAMIL NADU": [
        ("Tirunelveli", "Tenkasi"),
        ("Viluppuram", "Kallakurichi"),
        ("Kancheepuram", "Chengalpattu"),
        ("Vellore", "Ranipet"),
        ("Vellore", "Tirupathur"),
        ("Nagapattinam", "Mayiladuthurai"),
    ],
    "ASSAM": [
        ("Sonitpur", "Biswanath"),
        ("Sivasagar", "Charaideo"),
        ("Nagaon", "Hojai"),
        ("Jorhat", "Majuli"),
        ("Dhubri", "South Salmara Mancachar"),
        ("Karbi Anglong", "West Karbi Anglong"),
        ("Barpeta", "Bajali"),
        ("Baksa", "Tamulpur"),
    ],
    "ODISHA": [],
}


# Districts the NHA source has no rows for, and the district it files their
# facilities under instead. Found by counting NHA rows per LGD district and then
# reading where the audit rosters' CHCs and PHCs turn up: 30 of Baloda Bazar's
# under Balod, 34 of Kanker's and 16 of Dantewada's under Bastar. Assam's is the
# Guwahati case already noted in the merge report.
FILED_UNDER = {
    "CHHATTISGARH": [
        ("Balod", "Balodabazar-Bhatapara"),
        ("Bastar", "Uttar Bastar Kanker"),
        ("Bastar", "Dakshin Bastar Dantewada"),
    ],
    "ASSAM": [("Kamrup", "Kamrup Metro")],
}


def families(places):
    """{lgd code: codes that count as the same district when matching}."""
    fam = {}
    for state in CARVED_OUT:
        for parent, child in CARVED_OUT[state] + FILED_UNDER.get(state, []):
            # exact LGD spellings, looked up directly: these are our own constants
            p = places.code_of.get((state, entities.L._squash(parent)))
            c = places.code_of.get((state, entities.L._squash(child)))
            if p is None or c is None:
                raise ValueError(
                    f"CARVED_OUT names a district LGD does not have: {state} {parent} / {child}"
                )
            fam.setdefault(p, {p}).add(c)
            fam.setdefault(c, {c}).add(p)
    return fam


def college_words(e):
    """(every word a row of this college may use, the words that name it, the
    words that only say where it is)."""
    rk = e["report_key"]
    words = lambda text: {
        w for w in link.facility_tokens(text, link.DROP_COLLEGE) if len(w) > 1
    }  # noqa: E731
    tokens = set()
    for text in [e["name"], e["town"], e["district"]] + str(
        e["names_printed"] or ""
    ).split("|"):
        tokens |= words(text)
    tokens |= words(entities.COLLEGE_ALSO.get((rk, e["name_key"]), ""))
    by_place = e["entity_id"].endswith("-MCH-" + e["name_key"])
    return (
        tokens,
        words(e["town"] if by_place else e["name"]),
        words(e["town"]) | words(e["district"]),
    )


def compute_links(ents, facilities, fam):
    """Links for every facility-level entity. `facilities` is v_facility for the
    states the reports cover."""
    facilities = facilities.copy()
    facilities["keys"] = facilities["name"].map(link.facility_keys)
    by_state = {s: g.to_dict("records") for s, g in facilities.groupby("state")}
    for rows in by_state.values():
        for r in rows:
            r["lgd_district_code"] = (
                None if pd.isna(r["lgd_district_code"]) else int(r["lgd_district_code"])
            )
    fac = ents[ents["level"] == "FACILITY"]
    name_count = fac.groupby(["state", "entity_type", "name_key"]).size().to_dict()
    colleges = (
        fac[fac["entity_type"] == "MEDICAL_COLLEGE"]
        .groupby("lgd_district_code")
        .size()
        .to_dict()
    )
    raw = []
    for e in fac.to_dict("records"):
        code = (
            int(e["lgd_district_code"])
            if str(e["lgd_district_code"]).strip() not in ("", "nan")
            else None
        )
        entity = dict(
            e,
            lgd_district_code=code,
            alt_keys=[k for k in str(e["alt_keys"] or "").split("|") if k],
            district_keys=[k for k in str(e["district_keys"] or "").split("|") if k],
        )
        if e["entity_type"] == "MEDICAL_COLLEGE":
            entity["tokens"], entity["core"], entity["place"] = college_words(e)
            entity["sole_in_district"] = colleges.get(e["lgd_district_code"]) == 1
        found = link.link_entity(
            entity,
            by_state.get(e["state"], []),
            family=fam.get(code, {code}),
            unique_in_state=name_count[(e["state"], e["entity_type"], e["name_key"])]
            == 1,
        )
        for l in found:
            l["entity_type"] = e["entity_type"]
        raw += found
    kept, dropped = link.resolve_conflicts(raw)
    cols = [
        "entity_id",
        "facility_uid",
        "link_method",
        "name_similarity",
        "facility_name",
        "entity_type",
    ]
    return (pd.DataFrame(kept, columns=cols), pd.DataFrame(dropped, columns=cols))


VIEWS = """
CREATE OR REPLACE VIEW v_cag_entity AS
SELECT e.entity_id, e.state, e.level, e.entity_type, e.name, e.district, e.lgd_district_code,
       e.town, e.block, e.audited, e.sample_type, r.report_id,
       (SELECT count(*) FROM cag_facility_link l WHERE l.entity_id = e.entity_id) AS n_facility_rows,
       (SELECT count(*) FROM cag_value v WHERE v.entity_id = e.entity_id) AS n_values,
       e.names_printed, e.tables
FROM cag_entity e LEFT JOIN cag_report r ON r.report_key = e.report_key;

CREATE OR REPLACE VIEW v_cag_facility AS
SELECT l.facility_uid, e.entity_id, e.name AS cag_name, e.entity_type, e.state, e.district,
       e.lgd_district_code, e.audited, t.report_id, v.table_id, t.label AS table_label,
       t.title AS table_title, v.period, v.indicator, v.value, v.value_text, v.pdf_page,
       l.link_method, l.name_similarity
FROM cag_facility_link l
JOIN cag_entity e USING (entity_id)
JOIN cag_value v USING (entity_id)
JOIN cag_table t USING (table_id);

CREATE OR REPLACE VIEW v_cag_district AS
SELECT e.lgd_district_code, e.state, e.district, t.report_id, v.table_id, t.label AS table_label,
       t.title AS table_title, v.period, v.indicator, v.value, v.value_text, v.pdf_page
FROM cag_value v
JOIN cag_entity e USING (entity_id)
JOIN cag_table t USING (table_id)
WHERE e.level = 'DISTRICT';
"""


README = """# CAG audit data, tied to the facility list

Generated by `eda/cag/load.py` on {today}. Do not edit: rerun the script.

Source: four Comptroller and Auditor General performance-audit reports.

{reports}

{n_tables} tables were read out of them into {n_values:,} values. They describe
{n_districts} districts and {n_facilities:,} public facilities; {n_linked:,} of the
facilities are linked to {n_rows:,} rows of `exports/facilities_merged.csv`.

## Files

| File | One row per | Join on |
|---|---|---|
| `cag_facility_values.csv` | facility row and audit value | `facility_uid` |
| `cag_district_values.csv` | district and audit value | `lgd_district_code` |
| `cag_facility_links.csv` | audit facility and the facility row it is linked to | `facility_uid`, `entity_id` |
| `cag_entities.csv` | district or facility the audit tables are about | `entity_id` |
| `cag_unlinked.csv` | audit facility with no row in the facility list | `entity_id` |
| `cag_tables.csv` | table: report, title, PDF pages, printed header, row counts | `table_id` |
| `cag_indicators.csv` | table and indicator, with how many values it has | `table_id` |
| `cag_links_dropped.csv` | link set aside because two audit facilities claimed one row | |

`value` is the number; `value_text` is the cell as the report prints it.
`indicator` is `subject.measure` (`specialist.sanctioned`, `beds.functional`,
`opd.general_surgery` with 1 for yes). `period` is the date or year a value is
for. `pdf_page` is the page of the report PDF it was read from. A negative
vacancy or shortage is an excess.

## Three things to know before using it

1. **One audit facility is usually several rows.** The facility list still holds
   duplicates of public facilities, and an audit facility is linked to every row
   that is that facility. Do not add up `cag_facility_values.csv` across rows;
   count each `entity_id` once.
2. **The links are by name, within the district, and nobody has checked them.**
   `link_method` says how each was made:
{methods}
   Start any check with the fuzzy ones. `cag_unlinked.csv` lists the
   {n_unlinked} audit facilities that found no row.
3. **Coverage differs by state.** Named CHCs and PHCs exist for Chhattisgarh
   only (its full roster); elsewhere only the facilities the audit visited.
   The reports cover public facilities, so a private or mission hospital gets
   district-level context, not values of its own.

The numbers themselves were checked against the reports. {n_agree} of {n_checks}
column totals printed in the reports equal the sum of the extracted rows, across
the {n_total_tables} tables that print a total. {n_rows_ok} of the {n_rows_known} tables whose
length the report gives (a count in the text, or serial numbers) have that many
rows. No cell was left unread. The other tables have no total to check against.
"""


def write_readme(con):
    import datetime

    q = lambda sql: con.execute(sql).fetchall()  # noqa: E731
    one = lambda sql: q(sql)[0][0]  # noqa: E731
    checks = pd.read_csv(os.path.join(REF, "totals_check.csv"), dtype=str)
    text = README.format(
        today=datetime.date.today().isoformat(),
        reports="\n".join(
            f"- **{r[0]}** — {r[1]}, {r[2]} ({r[3]}): {r[4]} tables"
            for r in q("""SELECT r.state, r.title, r.report_no, r.report_id,
                                               (SELECT count(*) FROM cag_table t WHERE t.report_id = r.report_id)
                                        FROM cag_report r ORDER BY 1""")
        ),
        n_tables=one("SELECT count(*) FROM cag_table"),
        n_values=one("SELECT count(*) FROM cag_value"),
        n_districts=one("SELECT count(*) FROM cag_entity WHERE level = 'DISTRICT'"),
        n_facilities=one("SELECT count(*) FROM cag_entity WHERE level = 'FACILITY'"),
        n_linked=one(
            "SELECT count(*) FROM v_cag_entity WHERE level = 'FACILITY' AND n_facility_rows > 0"
        ),
        n_unlinked=one(
            "SELECT count(*) FROM v_cag_entity WHERE level = 'FACILITY' AND n_facility_rows = 0"
        ),
        n_rows=one("SELECT count(DISTINCT facility_uid) FROM cag_facility_link"),
        methods="\n".join(
            f"   - `{m}`: {n:,}"
            for m, n in q(
                "SELECT link_method, count(*) FROM cag_facility_link GROUP BY 1 ORDER BY 2 DESC"
            )
        ),
        n_checks=len(checks),
        n_agree=int((checks["agrees"] == "True").sum()),
        n_total_tables=checks["table_id"].nunique(),
        n_rows_known=one("SELECT count(*) FROM cag_table WHERE n_rows_expected <> ''"),
        n_rows_ok=one(
            "SELECT count(*) FROM cag_table WHERE n_rows_expected <> '' AND n_rows = n_rows_expected"
        ),
    )
    with open(os.path.join(OUT, "README.md"), "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"  wrote {os.path.join(OUT, 'README.md')}")


def main():
    read = lambda name: pd.read_csv(
        os.path.join(REF, name), dtype=str, keep_default_na=False
    )  # noqa: E731
    reports, tables, ents, values = (
        read(n) for n in ("reports.csv", "tables.csv", "entities.csv", "values.csv")
    )
    values["value"] = pd.to_numeric(values["value"], errors="coerce")
    values["pdf_page"] = values["pdf_page"].astype(int)
    ents["audited"] = ents["audited"] == "1"
    states = sorted(set(ents["state"]) - {""})

    con = duckdb.connect(DB)
    facilities = con.execute(
        "SELECT facility_uid, name, facility_type, type_class, ownership, state, district, "
        "lgd_district_code, latitude, longitude FROM v_facility WHERE state IN ("
        + ",".join("?" * len(states))
        + ")",
        states,
    ).df()
    facilities["lgd_district_code"] = facilities["lgd_district_code"].astype("Int64")
    facilities = facilities[
        facilities["type_class"].isna() | (facilities["type_class"] == "CARE")
    ]

    links, dropped = compute_links(ents, facilities, families(entities.Places()))
    ents_db = ents.copy()
    ents_db["lgd_district_code"] = pd.to_numeric(
        ents_db["lgd_district_code"], errors="coerce"
    ).astype("Int64")

    for name, frame in (
        ("cag_report", reports),
        ("cag_table", tables),
        ("cag_entity", ents_db),
        ("cag_value", values),
        ("cag_facility_link", links.drop(columns=["entity_type"])),
    ):
        con.register("_frame", frame)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _frame")
        con.unregister("_frame")
    con.execute(VIEWS)

    os.makedirs(OUT, exist_ok=True)

    def dump(query, name):
        path = os.path.join(OUT, name)
        con.execute(f"COPY ({query}) TO '{path}' (HEADER, DELIMITER ',')")
        n = con.execute(f"SELECT count(*) FROM ({query})").fetchall()[0][0]
        print(f"  {n:>7,} rows  {path}")

    print(f"loaded into {DB}")
    dump(
        "SELECT * FROM v_cag_facility ORDER BY state, district, cag_name, facility_uid, table_id, period, indicator",
        "cag_facility_values.csv",
    )
    dump(
        "SELECT * FROM v_cag_district ORDER BY state, district, table_id, period, indicator",
        "cag_district_values.csv",
    )
    dump(
        """SELECT l.facility_uid, f.name AS facility_name, f.facility_type, f.ownership, f.district AS facility_district,
                   f.latitude, f.longitude, e.entity_id, e.name AS cag_name, e.entity_type, e.state,
                   e.district AS cag_district, e.lgd_district_code, e.audited, l.link_method, l.name_similarity
            FROM cag_facility_link l JOIN cag_entity e USING (entity_id) JOIN v_facility f USING (facility_uid)
            ORDER BY e.state, e.district, e.name, l.facility_uid""",
        "cag_facility_links.csv",
    )
    dump(
        "SELECT * FROM v_cag_entity ORDER BY state, level, entity_type, district, name",
        "cag_entities.csv",
    )
    dump(
        """SELECT * FROM v_cag_entity WHERE level = 'FACILITY' AND n_facility_rows = 0
            ORDER BY state, entity_type, district, name""",
        "cag_unlinked.csv",
    )
    dump("SELECT * FROM cag_table ORDER BY table_id", "cag_tables.csv")
    dump(
        """SELECT v.table_id, t.label, t.state, t.level, t.entity_type, v.indicator,
                   count(*) AS n_values, count(v.value) AS n_numeric, min(v.value) AS min_value,
                   max(v.value) AS max_value
            FROM cag_value v JOIN cag_table t USING (table_id)
            GROUP BY ALL ORDER BY v.table_id, v.indicator""",
        "cag_indicators.csv",
    )
    con.register("_dropped", dropped)
    dump(
        "SELECT * FROM _dropped ORDER BY facility_uid, name_similarity DESC",
        "cag_links_dropped.csv",
    )
    write_readme(con)

    print("\naudit facilities linked to the facility list")
    for row in con.execute(
        """
        SELECT state, entity_type, count(*) entities, count(*) FILTER (n_facility_rows > 0) linked,
               sum(n_facility_rows) facility_rows
        FROM v_cag_entity WHERE level = 'FACILITY' GROUP BY 1, 2 ORDER BY 1, 2"""
    ).fetchall():
        print(
            f"  {row[0]:<13} {row[1]:<22} {row[3]:>4} of {row[2]:>4} linked  -> {int(row[4]):>5} facility rows"
        )
    print(
        "link methods:",
        dict(
            con.execute(
                "SELECT link_method, count(*) FROM cag_facility_link GROUP BY 1 ORDER BY 2 DESC"
            ).fetchall()
        ),
    )
    con.close()
    # launch.sh reloads when the database is newer than this file; closing the
    # connection is what last touches the database, so stamp the file after it
    os.utime(os.path.join(OUT, "README.md"))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] != "v2":
        # A build beside the current one gets its own tables and its own export
        # folder; exports/cag/ stays keyed to the build the map reads.
        DB = os.path.join(ROOT, "db", f"facilities_{sys.argv[1]}.duckdb")
        OUT = os.path.join(ROOT, "exports", sys.argv[1], "cag")
        if not os.path.exists(DB):
            sys.exit(f"no database at {DB}")
    main()
