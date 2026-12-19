# Contributing

This repository builds one list of India's health facilities out of nine
government sources, and serves it as a DuckDB database, flat files, and a
dashboard for researchers. The list feeds ASAR's IndoHealMap.

Most useful work here is about **whether the list is right**: are two rows the
same facility, is a facility missing, is a count trustworthy. The code exists to
make those questions answerable and the answers checkable.

Read these first, in order:

1. [README.md](README.md): what the data is and what it cannot answer.
2. [eda/04_MERGE_REPORT.md](eda/04_MERGE_REPORT.md): how records become
   facilities, and what that does not prove.
3. [eda/05_V3_CHECKLIST.md](eda/05_V3_CHECKLIST.md): what the current work
   fixed, and what is left.

## Set up

Python 3.12 or 3.13.

```bash
git clone git@github.com:ankit-raj78/nha-healthcare-dashboard.git
cd nha-healthcare-dashboard
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

### Get the database

The source CSVs are not in the repository, so you start from the built
databases, published as release files:

```bash
.venv/bin/python data_release.py          # v2: enough for the dashboard and the agent
.venv/bin/python data_release.py all      # v0 to v3: enough to rebuild v2 and v3
```

| File | What it is | Needed to |
|---|---|---|
| `db/facilities_v0.duckdb` | every source record, harmonized | rebuild anything |
| `db/facilities_v1.duckdb` | the v1 facility list | rebuild v2 with the same facility ids |
| `db/facilities_v2.duckdb` | **the current facility list** | run the dashboard and the agent |
| `db/facilities_v3.duckdb` | v2 with the public tiers matched across sources | compare with v2; not current yet |

`data_release.py` checks each file against the sha256 in `db/MANIFEST.json` and
never overwrites a file you already have. Delete a file to download it again.

If you need the source CSVs themselves (to change `eda/build_v0.py`), ask a
maintainer; they are working copies, not public downloads.

### Run it

```bash
.venv/bin/streamlit run dashboard.py      # the dashboard: http://localhost:8501
```

Everything but the *Ask* page works without an API key. For *Ask*, and for the
command line:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
.venv/bin/python ask.py --sql "how many CHCs are in Odisha?"
```

### Test

```bash
.venv/bin/python -m pytest                # under a minute
.venv/bin/black --check .                 # black 26.x; CI fails on a diff
```

Tests that need a database skip when it is missing, which is how CI runs them.
Run the whole suite locally, with the database, before you open a pull request.

## How the code is laid out

| Path | What |
|---|---|
| `eda/build_v0.py` | source CSVs → `facilities_v0.duckdb`, one row per source record |
| `eda/build_v2.py` | v0 → `facilities_v2.duckdb`: districts, types, ownership, matching, facility ids. `build("v3")` adds one pass |
| `eda/build_v3.py` | v2's pipeline plus `eda/public_tier.py` → `facilities_v3.duckdb` |
| `eda/resolve.py` | v2's matching rules, each named (`R2_SAME_POINT`, …) so a merge traces to its rule |
| `eda/public_tier.py` | v3's one-to-one matching of PHCs, CHCs and public hospitals within a district |
| `eda/benchmark.py` | any build against the CAG audit counts and name-identified pairs |
| `eda/cag/` | CAG audit tables: extracted from the PDFs, loaded, linked to facilities |
| `eda/<SOURCE>/` | one profile per source: what the file is, its traps, and the scripts behind every number |
| `agent.py` | the schema card, the read-only query path, and the model that writes SQL |
| `dashboard.py`, `ui/` | the researcher dashboard; one file per page in `ui/` |
| `data_release.py` | download (and, for maintainers, publish) the built databases |
| `tests/` | one test per rule or failure, named for the case it settles |

## Rules of the road

- **Never change a `facility_uid` as a side effect.** The map and the CAG links
  key on it. A new build inherits ids from the one before (`uid_crosswalk`), and
  a change of ids is a decision someone makes, not a by-product.
- **A new build goes beside the current one** (`facilities_v4.duckdb`), and the
  map moves to it only when someone decides it should. v2 must still rebuild
  byte for byte: `build("v2")` into a scratch folder and compare tables.
- **Every matching rule or guard gets a test named for the case it settles**,
  written from a real pair in the data (`test_a_phc_and_a_chc_of_one_village_stay_apart`).
  Write the test first and watch it fail.
- **Measure before and after.** Run `.venv/bin/python eda/benchmark.py` on the
  old and new build and put both in the pull request. A rule that lowers a count
  must say what it merged; read 25 of its pairs yourself.
- **Everything reads the database through `agent.connect()`.** It is the only
  connection that cannot reach files or the environment, and DuckDB refuses a
  second connection with other settings to a file that is already open.
- **No data or secrets in git.** Databases go in releases, never in commits.
  An API key goes in `.streamlit/secrets.toml` or the environment.
- **Say what is not established.** A report that a count improved says what
  would make it wrong. Nobody has labelled a pair by hand yet; do not write as
  if someone had.

## Where to help

Roughly from least to most code:

1. **Label review pairs.** Fill the `label` column of
   `eda/er_review_sample_v2.csv` (`match`, `no`, `unsure`), then run
   `.venv/bin/python eda/review_stats.py`. No code. This is the one thing that
   turns the matcher's quality into a measured number.
2. **Placeholder text stored as values.** About 9,000 cells hold `\N`, `NA`,
   `nan` or `0` where a value is missing: `city`, `email` and `address` from
   NIN, PM-JAY and CDAC_BB, and `block`. Turn them into NULL at ingest, with a
   test per source.
3. **Tamil Nadu "district hospitals".** 300 listed against 32 audited: most are
   government hospitals named by town. A typing problem, not a matching one.
4. **Rows with no place name.** About 15,000 PHC and CHC rows are named only
   "primary health center". The PHC file carries a `HAB_ID` and `BLOCK_ID` on
   every row; finding the lookup for those codes would name them.
5. **Districts NHA files under a neighbour.** Baloda Bazar's facilities sit
   under Balod, Kanker's and Dantewada's under Bastar. See the gap register.
6. **Coverage.** Odisha has 4 sub-centres against 6,688 audited, and NHA has no
   rows for West Bengal. These need new sources, not code: state sub-centre
   lists, and private-facility registers for the states NHA misses.

Open an issue before starting anything large, so two people do not build it
twice.

## For maintainers

### Publish a data release

After a build changes a database:

```bash
.venv/bin/python data_release.py --package data-YYYY-MM-DD   # dist/*.gz and db/MANIFEST.json
gh release create data-YYYY-MM-DD dist/*.gz --title "Facility database data-YYYY-MM-DD"
git add db/MANIFEST.json && git commit -m "Point data_release.py at data-YYYY-MM-DD"
```

Commit the manifest in the same pull request as the build change, so the code
and the data it downloads stay in step.

### Host the dashboard

The dashboard runs on [Streamlit Community Cloud](https://share.streamlit.io)
straight from this repository; on first start it downloads v2 from the release.

1. Sign in at share.streamlit.io with the GitHub account that owns the repository.
2. **Create app** → this repository, branch `main`, file `dashboard.py`.
   Under *Advanced settings* choose Python 3.12.
3. Optional, for the *Ask* page: under *Secrets* add
   `ANTHROPIC_API_KEY = "sk-ant-..."`. Every question is billed to that key;
   `FACILITY_ASK_LIMIT` (default 20) caps questions per visitor session.
4. **Deploy.** To limit who can open it, set *Sharing* to "Only specific people
   can view this app" and invite viewers by email; an account can have one
   private app.

A free app gets 690 MB to 2.7 GB of memory and sleeps after 12 hours without a
visitor; the next visitor wakes it.
