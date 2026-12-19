"""
Shared agent core for the health-facility database.

Both `ask.py` (CLI) and `dashboard.py` (Streamlit) import from here, so the
schema card, guardrails, and model choice can never drift between them.

Architecture: hybrid text-to-SQL. DuckDB produces every number; the model only
writes the SQL. See eda/00_PLAN.md for why this is not a vector RAG.
"""

import os
import re
import textwrap
import threading

import anthropic
import duckdb
import pandas as pd
from anthropic import beta_tool

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "db", "facilities_v2.duckdb")

MODEL = "claude-opus-5"
MAX_TOKENS = 16000

# The agent binds to the two views, never the base tables. Both are PII-free by
# construction (NIN's `Coder` column of internal staff names is never ingested).
VIEWS = (
    "v_facility",
    "v_source_record",
    "v_cag_facility",
    "v_cag_district",
    "v_cag_entity",
)

# Limits on any one query. On a hosted copy anyone who can open the dashboard
# can make the server run one, by typing SQL or by asking the model to write it.
TIMEOUT_S = float(os.environ.get("FACILITY_SQL_TIMEOUT_S", "30"))
MAX_ROWS = int(os.environ.get("FACILITY_SQL_MAX_ROWS", "100000"))
_CONFIG = {
    # No files, no network, no extensions, no environment: the database file
    # the connection was opened on is all a query can read.
    "enable_external_access": False,
    # ...and no query can SET that back.
    "lock_configuration": True,
    "memory_limit": os.environ.get("FACILITY_DB_MEMORY", "1GB"),
    "threads": int(os.environ.get("FACILITY_DB_THREADS", "2")),
}


SCHEMA_CARD = """
# facility database — schema card (v2 build)

Two read-only views of the facility list, and three of CAG audit data tied to it
(see "CAG audit data" below):

- **`v_facility`** — 317,625 rows, ONE ROW PER RESOLVED FACILITY. Query this for
  counts, rankings, and anything about facilities.
- **`v_source_record`** — 341,720 rows, one per source record, with
  `facility_uid` linking back to `v_facility`. Query this for provenance
  ("which datasets list this?") and per-source questions.

## THE CAVEAT THAT GOVERNS EVERY TOTAL
Entity resolution HAS been run, so `count(*)` on `v_facility` is a facility
count, not a record count. But NO HUMAN HAS VALIDATED THE MATCHER: there is no
hand-labelled pair set, so no precision or recall figure exists. A model
reviewer's labels were used to find weak rules; that is not a measurement.

The matcher is deliberately conservative. It absorbed 24,095 records (7.05%).
Missed matches are far more likely than false ones — about 4,200 rows still
share an identical name and coordinate with another row — so a total from
`v_facility` is best read as a SLIGHT OVER-COUNT. Say this when you report a
national, state or district total. Do not present it as an exact census.

## v_facility columns (one row per facility)

| column | notes |
|---|---|
| facility_uid | PK, e.g. "F0012345". Stable across builds where the facility did not change |
| name, name_norm | 100%. `name_core` is the name minus type words ('PHC KHERA' -> 'KHERA') |
| facility_type | 99.6% known — CONTROLLED ENUM, see Trap 1 |
| type_class | CARE / BLOOD / DIAG / RETAIL — coarse grouping |
| ownership | GOVERNMENT 195497 · PRIVATE_UNSPECIFIED 101412 · UNKNOWN 11257 · PRIVATE_FOR_PROFIT 6075 · PRIVATE_NOT_FOR_PROFIT 2318 · PPP 1066 — see Trap 6 |
| state, lgd_state_code | 100%, 36 values, UPPERCASE ('BIHAR', 'TAMIL NADU', 'NCT OF DELHI') |
| district, lgd_district_code | 99.8% — the LGD district name and code, see Trap 2 |
| block, village, city | sparse: 7%, 4%, 7% |
| pincode | 89.1% |
| latitude, longitude, geo_trust | position is the median of the cluster's trusted points; geo_trust true on 83.4% |
| phone, email, address | phone 4.5%, email 5.3%, address 91.3% |
| specialties, n_specialties | 6.5% — decoded names, '; '-separated, see Trap 3 |
| specialty_raw, specialty_code_system | the undecoded source codes behind `specialties` |
| bed_count | 0.1% — effectively unusable |
| is_24x7, abdm_enabled | 79.8%, NHA only. `is_24x7` is 'yes'/'no'; `abdm_enabled` is 'Yes'/'No' |
| n_source_records, n_sources, sources | e.g. n_sources=3, sources='CGHS,NHA,PMJAY' |
| resolution_status | SINGLE_SOURCE 298106 · MERGED_CROSS_SOURCE 12723 · MERGED_SAME_SOURCE 6791 · REVIEW_LARGE_CLUSTER 5 |
| first_snapshot, last_snapshot | date range of the contributing sources |

## v_source_record columns (provenance)
`record_uid`, `facility_uid`, `source_dataset`, `source_facility_id`, the
record's own `name`, `name_norm`, `name_core`, `address`, `city`, `phone`,
`email`, `latitude`, `longitude`, `geo_in_bbox`, `geo_trust`, `bed_count`,
`is_24x7`, `abdm_enabled`, `source_snapshot_date`, and for each harmonized field
the raw form, the canonical form and how it was derived:

- `facility_type_raw` → `facility_type`, `type_class` (`type_evidence`)
- `facility_ownership_raw` → `ownership` (`ownership_evidence`)
- `district_raw` → `district`, `lgd_district_code`, `lgd_state_code` (`district_method`)
- `state` (`state_before_repair`, `state_repaired`)
- `pincode` (`pincode_source`: 'column' or 'address')
- `specialty_raw`, `specialty_code_system`
- `prev_facility_uid` — the id this record's facility had in the v1 build

Source sizes: NHA 261905 · PHC 31958 · PMGSY 13700 · PMJAY 11284 · NIN 10327 ·
CDAC_BB 5678 · CHC 4237 · CGHS 1983 · NHP 648.

## Trap 1 — facility_type is an enum; use `=`, not LIKE
SUB_CENTRE 85805 · PHC 51645 · HOSPITAL 43536 · PHARMACY 28349 ·
WELLNESS_CENTRE 27740 · CLINIC 17382 · CHC 13556 · DIAGNOSTIC_LAB 10226 ·
DISPENSARY 7749 · AYUSH 6915 · MATERNITY_HOME 5280 · DENTAL 5146 ·
BLOOD_BANK 4343 · DISTRICT_HOSPITAL 2411 · MEDICAL_COLLEGE 2002 ·
BLOOD_STORAGE_UNIT 1446 · UNKNOWN 1275 · OTHER 856 ·
SUB_DISTRICT_HOSPITAL 718 · IMAGING_CENTRE 706 · PHYSIOTHERAPY 321 ·
DIALYSIS_CENTRE 218
The label is derived from NAME TOKENS first, source type column second, because
the source columns are unreliable. `WELLNESS_CENTRE` is mostly PHCs and
sub-centres relabelled as HWCs under Ayushman Bharat, so counting "PHCs" may
warrant including it; mention that rather than silently choosing.
Public tiers are OVER-COUNTED by leftover duplicates: for example Chhattisgarh
has about 455 CHC rows where the state's own roster lists 172. Say so when you
report a CHC, PHC or district-hospital count.

## Trap 2 — districts are LGD districts, but assignment is not perfect
`district` is the Local Government Directory name and `lgd_district_code` its
code; group and join on the code. 757 LGD districts have at least one facility.
Not every record got there the same way (`v_source_record.district_method`):
most carry a source code or an exact name; about 1,700 records in districts
that were later split or abolished were assigned to a successor by nearest
facility cluster or principal parent; about 500 facilities have no district.
No boundary polygons were used. District counts are good, not exact.
NHA — 77% of all records, and nearly all the private ones — has NO rows for 168
districts, among them Jaipur, Kota, Dehradun and Dharmapuri, and only 9 rows for
all of Odisha. A low private-facility count in a district may be missing data.

## Trap 3 — specialties are decoded, but cover few facilities
`specialties` holds names such as 'General Surgery; Orthopaedics; Urology'.
Filter with `specialties ILIKE '%Cardiology%'`. The vocabulary (facilities):
General Surgery 14225 · General Medicine 13920 · Obstetrics & Gynaecology 13146 ·
Emergency Room Packages 13115 · Orthopaedics 11168 ·
Paediatric medical management 8994 · Ophthalmology 7550 ·
Otorhinolaryngology 7300 · Urology 7052 · Neurosurgery 5942 · Polytrauma 5913 ·
Oral and Maxillofacial Surgery 5829 · Interventional Neuroradiology 5161 ·
Plastic & reconstructive surgery 5106 · Cardiology 4879 · Neo-natal care 4695 ·
Paediatric surgery 4453 · Medical Oncology 3790 · Surgical Oncology 3737 ·
Cardio-thoracic & Vascular surgery 3475 · Burns management 3344 ·
Paediatric cancer 2950 · Radiation Oncology 2944 ·
Mental Disorders Packages 2917 · OPD Diagnostic 26
These are PM-JAY / CGHS EMPANELMENT packages, not a service census. Only 20,771
facilities (6.5%) carry any. A facility with no specialty listed may still offer
it; you can answer "which listed hospitals are empanelled for cardiology", not
"which hospitals offer cardiology". Say which one you answered. There is no
anaesthesia category.

## Trap 4 — geo
Use `geo_trust` for anything spatial. 17% of facilities fail it (centroid
stacking, shared points, out-of-bbox). Distance: DuckDB has no PostGIS; use the
haversine formula in raw SQL.

## Trap 5 — NHA state labels were repaired, not assumed
NHA's state disagreed with its own address for a small number of rows. 115
records were moved to the state their pincode and source name point to
(`state_repaired`, with the old value in `state_before_repair`). After that,
NHA's state agrees with its pincode zone on 99.8% of rows. Residual errors are
possible in small states; flag an implausible result, do not explain it away.

## Trap 6 — most private facilities have no profit status
`PRIVATE_UNSPECIFIED` means the source said only "Private". For "public vs
private", add the three PRIVATE_* values together. Do NOT report a for-profit
versus not-for-profit split as if it covered the private sector: only 8,393
facilities carry one. `PRIVATE_NOT_FOR_PROFIT` is badly under-recorded; known
mission and trust hospitals often appear as PRIVATE_UNSPECIFIED or UNKNOWN.

## CAG audit data — what the State audits found, tied to the facility list

Four Comptroller and Auditor General performance-audit reports: Chhattisgarh,
Odisha and Tamil Nadu (Public Health Infrastructure and Management of Health
Services, 2024, data mostly as of March 2022) and Assam (Select District
Hospitals, 2021, data to 2018-19). 49 tables were read out of them. NOTHING HERE
COVERS ANY OTHER STATE, and the reports cover PUBLIC facilities only.

- **`v_cag_district`** — one row per LGD district, table, period and indicator.
  Columns: `lgd_district_code`, `state`, `district`, `report_id`, `table_id`,
  `table_label`, `table_title`, `period`, `indicator`, `value`, `value_text`,
  `pdf_page`. Join to `v_facility` on `lgd_district_code`.
- **`v_cag_facility`** — one row per `facility_uid` and audit value. Columns:
  `facility_uid`, `entity_id`, `cag_name`, `entity_type`, `state`, `district`,
  `lgd_district_code`, `audited`, `report_id`, `table_id`, `table_label`,
  `table_title`, `period`, `indicator`, `value`, `value_text`, `pdf_page`,
  `link_method`, `name_similarity`. Join to `v_facility` on `facility_uid`.
- **`v_cag_entity`** — one row per district or facility the audit tables are
  about, linked or not. Columns: `entity_id`, `state`, `level`
  (FACILITY / DISTRICT), `entity_type` (DISTRICT_HOSPITAL, CHC, PHC,
  MEDICAL_COLLEGE, SUB_DISTRICT_HOSPITAL, DISTRICT), `name`, `district`,
  `lgd_district_code`, `town`, `block`, `audited`, `sample_type`, `report_id`,
  `n_facility_rows`, `n_values`, `names_printed`, `tables`.

`indicator` is `subject.measure`, e.g. `specialist.sanctioned`,
`specialist.in_position`, `medical_officer.vacancy_pct`, `beds.functional`,
`opd.general_surgery` (1 yes / 0 no), `surgeries_per_surgeon.general_surgery`,
`bls_ambulance.shortage`. Find what exists before filtering:
   SELECT DISTINCT table_id, table_title, indicator FROM v_cag_district WHERE state = 'ODISHA';
`value` is numeric; `value_text` is the cell as printed (keep it for 'NA', '#').
`period` is the year or date a value is for ('March 2022', '2018-19'); a table
can carry several years. A negative vacancy or shortage means an excess.
`audited` marks the facilities the audit team visited (its test-checked sample).

### CAG trap A — an audit facility maps to SEVERAL facility rows
The facility list still holds duplicates, so one CHC in the audit is linked to
every row that is that CHC. NEVER sum `v_cag_facility.value` over facility rows:
count or sum over DISTINCT `entity_id`, or query `v_cag_entity` and the base
tables through `entity_id`. Use `v_cag_facility` to put audit values on a
facility or a map, not to total them.

### CAG trap B — the links are by name and nobody has checked them
1,019 of 1,172 audit facilities are linked, to 1,558 facility rows. A link was
made on the name within the district (`link_method`): exact for most, a spelling
variant for some (`district_name_fuzzy`, `district_name_folded`). The 153
unlinked ones are in `v_cag_entity` with `n_facility_rows = 0`. Say that a
facility-level answer rests on name matching.

### CAG trap C — what a table covers differs by state
District hospitals: every one in Chhattisgarh (23), Odisha (32 DHHs) and Assam
(25), 13 to 32 in Tamil Nadu depending on the table. CHCs and PHCs by name: all
of Chhattisgarh (172 and 776) and only the audited handful elsewhere; Odisha
gives CHC and PHC staffing as DISTRICT totals. Specialist posts by specialty
exist per hospital for Odisha DHHs and 18 Tamil Nadu DHQHs only, and Tamil
Nadu's has no anaesthesia row. If a state or tier has no table for the question,
say so; do not answer from a different state's table.

## Worked examples

Q: How many facilities in Bihar?
   SELECT count(*) FROM v_facility WHERE state = 'BIHAR';

Q: Public vs private split
   SELECT CASE WHEN ownership LIKE 'PRIVATE%' THEN 'PRIVATE' ELSE ownership END o,
          count(*) FROM v_facility GROUP BY 1 ORDER BY 2 DESC;

Q: How many CHCs are there?
   SELECT count(*) FROM v_facility WHERE facility_type = 'CHC';

Q: Facilities per district in a state
   SELECT district, lgd_district_code, count(*) n FROM v_facility
   WHERE state = 'CHHATTISGARH' GROUP BY 1, 2 ORDER BY 3 DESC;

Q: Hospitals empanelled for cardiology in a district
   SELECT name, ownership, latitude, longitude FROM v_facility
   WHERE state = 'ASSAM' AND district = 'CACHAR' AND specialties ILIKE '%Cardiology%';

Q: Which facilities are confirmed by more than one source?
   SELECT sources, count(*) n FROM v_facility WHERE n_sources > 1
   GROUP BY 1 ORDER BY 2 DESC;

Q: Which datasets list a particular facility, and what did each call it?
   SELECT s.source_dataset, s.name, s.facility_type_raw
   FROM v_source_record s JOIN v_facility f USING (facility_uid)
   WHERE f.name ILIKE '%devamatha%';

Q: How much did resolution actually collapse, per source?
   SELECT source_dataset, count(*) records, count(DISTINCT facility_uid) facilities
   FROM v_source_record GROUP BY 1 ORDER BY 2 DESC;

Q: What did the audit find at the district hospital of Balod?
   SELECT t.label AS table_label, v.period, v.indicator, v.value, v.value_text
   FROM cag_value v JOIN cag_table t USING (table_id) JOIN v_cag_entity e USING (entity_id)
   WHERE e.state = 'CHHATTISGARH' AND e.district = 'Balod' AND e.entity_type = 'DISTRICT_HOSPITAL'
   ORDER BY 1, 3;

Q: Specialist vacancy at every district hospital in Odisha
   SELECT e.name, max(value) FILTER (indicator = 'specialist.sanctioned') sanctioned,
          max(value) FILTER (indicator = 'specialist.in_position') in_position
   FROM cag_value v JOIN v_cag_entity e USING (entity_id)
   WHERE v.table_id = 'OD-A2.2' GROUP BY 1 ORDER BY 1;

Q: Bed shortage by district in Chhattisgarh, with the facilities we list there
   SELECT d.district, d.value AS bed_shortage_pct,
          (SELECT count(*) FROM v_facility f WHERE f.lgd_district_code = d.lgd_district_code) facilities
   FROM v_cag_district d WHERE d.table_id = 'CG-A5.1' AND d.indicator = 'beds.shortage_pct'
   ORDER BY 2 DESC;

Q: Map the audited CHCs of Chhattisgarh with their medical-officer vacancy
   SELECT f.name, f.latitude, f.longitude, c.value AS mo_vacancy_pct
   FROM v_cag_facility c JOIN v_facility f USING (facility_uid)
   WHERE c.table_id = 'CG-A2.2' AND c.indicator = 'medical_officer.vacancy_pct';

Q: Facilities within 10km of a point (lat0, lon0)
   SELECT name, state, district,
          6371 * 2 * asin(sqrt(pow(sin(radians(latitude - {lat0})/2), 2)
            + cos(radians({lat0})) * cos(radians(latitude))
            * pow(sin(radians(longitude - {lon0})/2), 2))) AS km
   FROM v_facility WHERE geo_trust GROUP BY ALL HAVING km < 10 ORDER BY km;
"""

SYSTEM = f"""You answer questions about a database of Indian government health-facility
records by writing DuckDB SQL and running it with the `run_sql` tool.

Rules:
- Every number you report must come from a query you actually ran. Never estimate.
- Call `get_schema_card` before your first query in a session.
- If a query errors, read the error and fix the SQL rather than giving up.
- Report the caveats that apply to the specific answer — especially the
  unvalidated-matcher caveat on any total, the leftover-duplicates caveat on
  public-tier counts, and the coverage caveat on any district-level breakdown.
- If a question cannot be answered from this data (bed counts outside the four
  audited states, services a facility offers beyond its empanelment packages,
  exact facility counts), say so plainly and explain what is missing. Do not substitute a number that
  answers a different question.
- When a result is a list of places, prefer selecting latitude and longitude too
  so the caller can map it.
- Answer in prose, leading with the result. Keep it tight — the caller sees your
  SQL and result tables separately, so do not repeat them row by row.

{SCHEMA_CARD}
"""


def worked_examples() -> list[tuple[str, str]]:
    """The schema card's worked examples as (question, SQL), ready to run.

    The SQL page offers these. An example with a {placeholder} is left out.
    """
    section = SCHEMA_CARD.split("## Worked examples", 1)[1]
    examples = []
    for block in re.split(r"\n\s*\n", section.strip()):
        lines = block.strip("\n").splitlines()
        if not lines or not lines[0].startswith("Q: "):
            continue
        sql = textwrap.dedent("\n".join(lines[1:])).strip()
        if sql and "{" not in sql:
            examples.append((lines[0][3:].strip(), sql))
    return examples


def connect(db: str | None = None) -> duckdb.DuckDBPyConnection:
    """A read-only connection that can reach the facility database and nothing else.

    Everything in the app opens the database through here. DuckDB refuses a
    second connection to an open file with different settings, so a page that
    connected any other way would fail whenever a query was running.
    """
    return duckdb.connect(db or DB, read_only=True, config=_CONFIG)


def check_sql(query: str) -> str | None:
    """Why a query may not run, or None if it may: one statement, and a read."""
    try:
        statements = duckdb.extract_statements(query)
    except duckdb.Error as e:
        return f"could not parse the query: {e}"
    if len(statements) != 1:
        return "send one statement at a time."
    if statements[0].type != duckdb.StatementType.SELECT:
        return "only SELECT / WITH queries are allowed; this connection is read-only."
    return None


def execute_sql(
    query: str,
    *,
    max_rows: int = MAX_ROWS,
    timeout_s: float = TIMEOUT_S,
    db: str | None = None,
) -> tuple[pd.DataFrame | None, str | None]:
    """Run one read-only query. Returns (dataframe, error).

    At most `max_rows` rows come back, in the query's own order;
    `df.attrs["truncated"]` says whether there were more. A query still running
    after `timeout_s` seconds is stopped.
    """
    err = check_sql(query)
    if err:
        return None, err
    try:
        con = connect(db)
    except Exception as e:
        return None, str(e)
    timer = threading.Timer(timeout_s, con.interrupt)
    timer.daemon = True
    timer.start()
    try:
        df = con.sql(query).limit(max_rows + 1).df()
    except duckdb.InterruptException:
        return None, f"the query ran longer than {timeout_s:g} s and was stopped."
    except Exception as e:
        return None, str(e)
    finally:
        timer.cancel()
        con.close()
    truncated = len(df) > max_rows
    df = df.head(max_rows)
    df.attrs["truncated"] = truncated
    return df, None


def make_tools(log: list) -> list:
    """The model's tools for one question, writing every query it runs to `log`.

    Each entry: {"sql": str, "df": DataFrame | None, "error": str | None}. The
    log is per question so that, on a hosted copy, two people asking at once
    never see each other's queries.
    """

    @beta_tool
    def run_sql(query: str) -> str:
        """Run a read-only DuckDB SELECT against the facility database.

        Args:
            query: A single SELECT (or WITH ... SELECT) statement. Query
                `v_facility` (one row per resolved facility) and `v_source_record`
                (provenance); they join on `facility_uid`. CAG audit data is in
                `v_cag_district`, `v_cag_facility` and `v_cag_entity`. Results are
                truncated to 100 rows.
        """
        df, err = execute_sql(query)
        log.append({"sql": query.strip(), "df": df, "error": err})
        if err:
            return f"SQL ERROR: {err}"
        if df.empty:
            return "0 rows."
        out = df.head(100).to_string(index=False)
        if len(df) > 100:
            more = "or more " if df.attrs.get("truncated") else ""
            out += f"\n… {len(df):,} rows {more}in total, showing first 100."
        return out

    @beta_tool
    def get_schema_card() -> str:
        """Return the schema, column semantics, known data-quality traps, and example queries."""
        return SCHEMA_CARD

    return [run_sql, get_schema_card]


def build_client() -> anthropic.Anthropic:
    """Resolves ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN, or an `ant auth login` profile."""
    return anthropic.Anthropic()


def answer(client: anthropic.Anthropic, messages: list) -> tuple[str, list, list]:
    """Run one agent turn.

    Returns (reply_text, updated_messages, queries) where `queries` is the list
    of SQL statements executed this turn with their result frames.
    """
    log: list = []
    kwargs = dict(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        thinking={"type": "adaptive"},
        system=SYSTEM,
        tools=make_tools(log),
        messages=messages,
    )
    # Claude Opus 5's safety classifiers can decline a request; server-side
    # fallbacks re-run it on the recommended model within the same call.
    try:
        turns = list(
            client.beta.messages.tool_runner(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
            )
        )
    except anthropic.BadRequestError:
        turns = list(client.beta.messages.tool_runner(**kwargs))

    queries = list(log)
    if not turns:
        return "(no response)", messages, queries

    final = turns[-1]
    if final.stop_reason == "refusal":
        return "This request was declined by safety classifiers.", messages, queries

    text = "\n".join(b.text for b in final.content if b.type == "text").strip()
    return (
        (text or "(empty response)"),
        messages + [{"role": "assistant", "content": final.content}],
        queries,
    )


def db_stats() -> pd.DataFrame:
    """Per-source record counts and the facilities they resolve to, for the sidebar."""
    df, _ = execute_sql(
        "SELECT source_dataset AS source, count(*) AS records, "
        "       count(DISTINCT facility_uid) AS facilities "
        "FROM v_source_record GROUP BY 1 ORDER BY 2 DESC"
    )
    return df if df is not None else pd.DataFrame()


def resolution_summary() -> dict:
    """Headline numbers for the dashboard."""
    df, _ = execute_sql(
        "SELECT (SELECT count(*) FROM v_source_record) AS records, "
        "       (SELECT count(*) FROM v_facility) AS facilities, "
        "       (SELECT count(*) FROM v_facility WHERE n_sources > 1) AS multi_source"
    )
    return df.iloc[0].to_dict() if df is not None and not df.empty else {}
