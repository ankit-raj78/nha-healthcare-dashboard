# Indian Health Facility Data

Nine government health-facility datasets, profiled, harmonized, and joined into
one DuckDB database, with CAG audit findings for four states tied to the same
facilities and districts. A dashboard lets researchers browse it, read what
each column means, see how far to trust it, and query it in SQL or plain English.

`exports/facilities_merged.csv` is the facility list behind ASAR's IndoHealMap.
Since 2026-12-16 it is the **v2** build; the list it replaced is in `exports/v1/`.
A **v3** build with the public tiers matched across sources sits beside it in
`exports/v3/` and is not yet what anything reads; see [v3](#v3).

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python data_release.py            # download the database (about 40 MB)
.venv/bin/streamlit run dashboard.py        # the dashboard

export ANTHROPIC_API_KEY=sk-ant-...         # only for asking in plain English
.venv/bin/python ask.py --sql "how many facilities are in Bihar?"
```

To work on the project, start with **[CONTRIBUTING.md](CONTRIBUTING.md)**.

The dashboard's pages: *Overview* (sources, coverage, known limits), *Data
dictionary*, *Data quality* (the list against the CAG audit counts), *Explore
facilities* (filter, map, download, and every source's record of a facility),
*SQL*, and *Ask in plain English*. Only *Ask* needs an API key.

For *Ask*, the model writes SQL; **DuckDB produces the numbers**. Aggregations are never
guessed by the LLM — that's why this is a hybrid text-to-SQL agent rather than a
vector RAG over the rows. Every answer shows the SQL it ran, so you can check it.

Model: `claude-opus-5` with adaptive thinking ($5 / $25 per MTok).

## Layout

| Path | What |
|---|---|
| `agent.py` | Shared core — schema card, the read-only query path, model config |
| `dashboard.py`, `ui/` | Streamlit dashboard; one file per page in `ui/` |
| `ask.py` | CLI |
| `data_release.py` | Downloads the built databases from a GitHub release; `--package` makes one |
| `launch.sh` | Builds the DB from `datasets/` or downloads it, then starts the dashboard |
| `datasets/` | The 10 source CSVs — untracked, 124 MB |
| `eda/` | Per-dataset profiles, the plan, and the gap register |
| `eda/build_v0.py` | Ingests all 10 CSVs → `db/facilities_v0.duckdb` (one row per source record) |
| `eda/build_v1.py` | Homogenizes vocabularies + resolves entities → `db/facilities_v1.duckdb` (one row per facility) |
| `eda/build_v2.py` | LGD districts, same-source duplicates, pincodes, specialties, stable ids → `db/facilities_v2.duckdb` |
| `eda/build_v3.py` | The v2 pipeline plus one-to-one matching on the public tiers → `db/facilities_v3.duckdb` |
| `eda/homogenize.py` | Controlled enums for type/ownership, within-state district clustering |
| `eda/resolve.py` | Geo-primary blocking, rule-based matching, transitive closure |
| `eda/public_tier.py` | v3: PHCs, CHCs and public hospitals matched across sources inside a district and tier |
| `eda/benchmark.py` | Any build against the CAG audit counts, the PHC file, and name-identified pairs |
| `eda/lgd.py` | Resolves every record to an LGD district code |
| `eda/enrich.py` | Pincode from address, specialty decoding, ownership and type refinements |
| `eda/reference/` | LGD district list, reviewed district aliases, specialty codebook |
| `eda/review_stats.py` | Agreement between the matcher and the review labels, per rule |
| `eda/export.py` | Database → `exports/` (v2, what the map loads); `export.py v1` → `exports/v1/`, `export.py v3` → `exports/v3/` |
| `eda/cag/` | CAG audit tables: read them out of the PDFs, name their districts and facilities, link them to `facility_uid` |
| `eda/reference/cag/` | The extracted CAG tables as CSV (the PDFs themselves are not in the repo) |
| `tests/` | `pytest` — the v2, v3 and CAG rules, each written against a failure seen in the data |
| `db/` | Built databases — untracked; `db/MANIFEST.json` names the release to download them from |
| `exports/` | Flat-file copies for the map — untracked, regenerate with `eda/export.py` and `eda/cag/load.py` |
| `archive/` | Superseded prior work (see below) |

`ask.py` and `dashboard.py` both import `agent.py`, so the schema card and
guardrails cannot drift between the two interfaces. Every query from either,
typed or model-written, runs on a connection that is read-only, sees nothing but
the database file, and is stopped after 30 seconds.

Start with **[eda/00_PLAN.md](eda/00_PLAN.md)** for the architecture,
**[eda/02_PHASE1_FINDINGS.md](eda/02_PHASE1_FINDINGS.md)** for what the data
actually contains, and **[eda/03_GAP_REGISTER.md](eda/03_GAP_REGISTER.md)** for
what's missing and what to go fetch,
**[eda/04_MERGE_REPORT.md](eda/04_MERGE_REPORT.md)** for how the merge works and
what it does not prove, and
**[eda/05_V3_CHECKLIST.md](eda/05_V3_CHECKLIST.md)** for what v3 addresses and
what it leaves.

## The data

341,720 source records across 10 datasets:

```
NHA 261,905 · PHC 31,958 · PMGSY 13,700 · PMJAY 11,284 · NIN 10,327
CDAC_BB 5,678 · CHC 4,237 · CGHS 1,983 · NHP 648
```

Raw line counts were wrong for 5 of 6 datasets checked — embedded newlines,
blank-row blocks, and duplicated files inflated them by 8,100 rows before any
deduplication. NHA's 323,460 raw rows collapse to **258,756 real facilities**
once a `24/7` yes/no fan-out is removed.

**v1 resolved these to 323,359 facilities** — 18,361 records absorbed (5.4%),
13,491 facilities confirmed by more than one source. `facility_type` is a
22-value enum, `ownership` a 5-value enum, and district spellings are clustered
1,051 → 914.

**The matcher has no measured precision.** There is no hand-labeled pair set, so
the 5.4% is unvalidated. It is deliberately conservative — a false merge destroys
a facility invisibly, a missed merge only leaves the count high — so totals still
lean high, and the agent is instructed to say so. `eda/er_review_sample.csv`
holds 285 stratified pairs; labeling them is what turns this into a number.

## v2

`eda/build_v2.py` builds `db/facilities_v2.duckdb` beside v1. **v2 is the current
build**: the agent, the dashboard and `exports/` all read it. v1 stays on disk
because v2 takes its facility ids from it; `exports/v1/` keeps the old list, and
`exports/uid_crosswalk_v1_to_v2.csv` maps every v1 id to its v2 id for anything
still keyed on one.

341,720 source records → **317,625 facilities** (v1: 323,359).

| | v1 | v2 |
|---|---|---|
| districts | 948 clustered spellings | **LGD district code on 99.8% of facilities**, 757 districts |
| duplicates inside one source | never merged | merged on identity only: a repeated source id, or an identical name at one point |
| pincode | 10.5% | **89.1%**, read from the end of NHA's addresses |
| ownership known | 85.3% | **96.5%**; a bare "Private" no longer claims for-profit |
| specialties | undecoded codes | decoded for 20,771 facilities, both code systems in one vocabulary |
| blood banks | 4,873; 277 registry rows merged into the host hospital | 5,789; none merged into a hospital |
| NHA rows under the wrong state | scope unknown | 115 rows moved; NHA's state agrees with its pincode zone on 99.8% of rows |
| facility ids | positional | inherited from v1; `uid_crosswalk` maps every v1 id to its v2 id |

v2 also tightens v1's fuzzy rules, which had chained unrelated facilities
together (eleven hospitals on one road in Bareilly; every sector dispensary in
Chandigarh; a government hospital with the private one next door). That splits
1,593 v1 facilities back apart. Each guard has a test named for the failure it
answers in `tests/test_resolve_v2.py`.

**Still not measured.** Nobody has hand-labeled the review pairs. A model
reviewer that did not see the matcher's decisions judged 248 of 263 accepted
pairs (94%) to be the same facility on a first pass, and its disagreements drove
most of the guards above. That is evidence about where the rules were weak. It
is not a precision figure: see "Review" in
[eda/04_MERGE_REPORT.md](eda/04_MERGE_REPORT.md) for why, and
`eda/review_stats.py` for the numbers. Filling in the `label` column of
`eda/er_review_sample_v2.csv` is still what would make it one.

**Known limits of v2**

- District assignment uses no boundary polygons. 172 records are placed by
  location alone and 729 have no district; `district_method` says which.
- A district that has since been split is divided between its successors by
  nearest facility cluster (`alias_split`, 908 records). Six Rajasthan districts
  abolished in 2024 go wholly to their principal parent (`alias_parent`, 778).
- NHA files Guwahati under Kamrup, not Kamrup Metro, and v2 keeps what NHA says.
- NHA has no rows at all for 168 LGD districts, among them Jaipur, Kota, Dehradun
  and Dharmapuri. Other sources cover the public tiers there; private facilities
  in those districts are largely missing.
- **For some of those districts NHA files the facilities under a neighbour, and
  v2 keeps what NHA says.** NHA has no rows coded to Baloda Bazar, Kanker or
  Dantewada. Linking the CAG rosters showed where they are: 30 of Baloda Bazar's
  CHCs and PHCs sit under Balod, and 50 of Kanker's and Dantewada's under Bastar.
  Balod and Bastar are over-counted and those three under-counted until the rows
  are re-districted by location. Other states have not been checked for this.
- The matcher is conservative. Roughly 4,900 rows still share a name and a
  coordinate with another row, and generic rows such as PMGSY's `bedded hospital`
  stay separate from the hospital they sit on.
- Beds (0.1%) and block (7%) are as empty as before. No source here has them.
- **The public tiers are over-counted two to three times** wherever more than
  one source lists them: Chhattisgarh has 776 PHCs by the CAG audit and 1,997
  here. v2 expects two sources to place one facility within about 150 m of each
  other, and on these tiers they are hundreds of metres to kilometres apart.
  This is what v3 is for.

## v3

`eda/build_v3.py` builds `db/facilities_v3.duckdb` beside v2, and
`eda/export.py v3` writes `exports/v3/`. **Nothing reads v3 yet**: the map, the
agent and the dashboard stay on v2 until someone switches them. Every v3 id is a
v2 id, and `exports/v3/uid_crosswalk_v2_to_v3.csv` maps the 8,773 v2 ids that
merged into another.

v3 is the v2 pipeline with one more pass. Inside one district and one tier it
pairs PHCs, CHCs, sub-district and district hospitals and medical colleges
across sources one-to-one: on the same place name, on a spelling of it, or, for
a row with no place name, on the two being each other's nearest.

| | v2 | v3 |
|---|---:|---:|
| facilities | 317,625 | 308,852 |
| Chhattisgarh PHCs (audited 776) | 1,997 | 1,488 |
| Chhattisgarh CHCs (audited 172) | 455 | 310 |
| Odisha CHCs (audited 382) | 673 | 472 |
| PHCs nationally | 51,645 | 44,986 |
| CHCs nationally | 13,556 | 10,567 |
| same-named records of two sources that merged | 40% | 82% |
| CAG-named facilities matching exactly one row, of 1,172 | 576 | 828 |

```bash
.venv/bin/python eda/build_v3.py          # needs db/facilities_v2.duckdb, for the ids
.venv/bin/python eda/benchmark.py         # v2 and v3 against the audited counts
.venv/bin/python eda/export.py v3         # -> exports/v3/
.venv/bin/python eda/cag/load.py v3       # CAG tables into v3 -> exports/v3/cag/
```

**It removes about half of the measured over-count, not all of it.** Of the
1,488 PHCs Chhattisgarh still lists, 403 are one source's row with no place
name whose nearest counterpart is too far to identify, and 564 are one source's
named row. **It does nothing for coverage**: Odisha still has 4 sub-centres
against 6,688 audited, because no source here lists them.

**No person has checked a v3 merge.** The evidence is a model's reading of 100
sampled pairs, pincode agreement in line with v2's own rules, and the CAG names.
[eda/05_V3_CHECKLIST.md](eda/05_V3_CHECKLIST.md) has each problem addressed, the
evidence, and what is left.

## CAG audit data

Four Comptroller and Auditor General performance audits, read out of their PDFs
and tied to the facility list: Chhattisgarh (Report 2 of 2024), Odisha (Report 7
of 2024), Tamil Nadu (Report 5 of 2024) and Assam (Report 3 of 2021, district
hospitals only).

```bash
.venv/bin/python eda/cag/extract.py <folder with the four PDFs> [--raw]   # PDFs -> eda/reference/cag/
.venv/bin/python eda/cag/load.py                                          # -> database and exports/cag/
```

`extract.py` needs the PDFs and `pdfplumber`; its output is committed, so
`load.py` and everything after it do not. Rerun `load.py` after every
`build_v2.py`, which rebuilds the database without the CAG tables. `load.py v3`
does the same for v3 and writes to `exports/v3/cag/`, leaving `exports/cag/` on
v2's ids.

**What is in it.** 49 tables, 26,504 values: staffing (sanctioned posts, in
position, vacancy) for every district hospital, CHC and PHC of Chhattisgarh and
every district headquarter hospital of Odisha; specialists by department for
Odisha's DHHs and 18 Tamil Nadu DHQHs; OPD, IPD and line services, beds,
surgeries per surgeon, ambulances and district-level staffing. They cover 103
districts and 1,172 public facilities. `--raw` also writes every appendix of all
four reports cell for cell (124 files in `eda/reference/cag/raw/`); the tables
not listed in `eda/cag/specs.py` are only there.

**How it joins.** District rows carry an LGD district code. Facility rows are
linked to `facility_uid` by name within the district: 1,019 of the 1,172 audit
facilities are linked, to 1,558 rows of the facility list. `exports/cag/README.md`
lists the files; the agent reads the same data as `v_cag_district`,
`v_cag_facility` and `v_cag_entity`.

**What was checked.** Every count column that a report totals was summed and
compared: 278 of 278 agree. Every table with a known length has that many rows.
No cell was left unread.

**What was not.**

- Nobody has checked the links by hand. 1,258 are an exact name in the district,
  235 a spelling variant, 65 a medical college matched on the words of its name.
  `link_method` and `name_similarity` are there for a reviewer.
- One audit facility links to every duplicate of it in the list, on purpose.
  Count audit facilities by `entity_id`, never by facility row.
- 153 audit facilities found no row: 100 PHCs and 7 CHCs of Chhattisgarh, 24 of
  the 26 PHCs the Tamil Nadu audit visited, 20 medical colleges and 2 Tamil Nadu
  DHQHs. `exports/cag/cag_unlinked.csv` names them.
- Named CHCs and PHCs exist for Chhattisgarh only. Elsewhere the reports name
  only the facilities they visited, and give the rest as district totals.
- The reports are about public facilities. A private or mission hospital gets
  the context of its district, not values of its own.
- About 75 appendices are not curated: procurement, finance, equipment lists,
  and the tables laid out with the sampled hospitals across the top.

## What it can and can't answer

Works: facility counts and rankings by state and LGD district, type counts
against a real enum, public/private splits, blood bank vs storage unit,
geographic and radius queries, single-facility lookup, provenance — which
datasets list a given facility and what each one called it — hospitals
empanelled for a specialty package, and, for the four audited states, what the
CAG audit recorded for a district or a public facility.

Doesn't work:

- **Services a facility offers.** `specialties` holds PM-JAY and CGHS empanelment
  packages for 6.5% of facilities. It is not a service census, and has no
  anaesthesia category.
- **Bed counts** outside the CAG tables. 0.1% populated in the facility sources.
- **Exact facility counts.** The matcher is conservative and unvalidated, and
  in v2, which the agent reads, PHCs and CHCs are listed two to three times
  where several sources cover them. v3 removes about half of that.
- **Profit status of private facilities.** Most sources say only "Private".

## Privacy

The agent binds to `v_facility`, a view that is PII-free by construction: NIN's
`Coder` column (internal staff names) is never ingested from the source CSV.

## Archived prior work

The earlier merge pipeline (`master_merger.py`, the Streamlit dashboards, and
`healthcare_master_dataset.csv`) is superseded and moved to `archive/`. It is
**not** used as a baseline — its output carried ~62K duplicate NHA rows and 351
phantom NHP rows, and its match rates were never validated. Code and reports are
zipped at `archive/prior_work_code.zip`; the bulk data sits under `archive/dirs`
(1.7 GB) and `archive/derived_data` (395 MB), deletable once you're satisfied
nothing is needed from them.
