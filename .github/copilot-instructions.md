# Instructions for coding assistants

Read CONTRIBUTING.md before changing anything. In short:

- This repository builds one list of Indian health facilities from nine sources
  and serves it as DuckDB databases (`db/facilities_v*.duckdb`), a researcher
  dashboard (`dashboard.py`, pages in `ui/`), and a text-to-SQL agent
  (`agent.py`). Get the databases with `python data_release.py`.
- Every query reads the database through `agent.connect()`, a read-only
  connection that cannot reach files or the environment. Do not open the
  database any other way in the app.
- Never change `facility_uid` values as a side effect: the map and the CAG links
  key on them. A new build goes beside the current one.
- Every matching rule or guard gets a test named for the real case it settles,
  written first. Measure a matching change with `python eda/benchmark.py`
  before and after.
- Format with black 26.x. Run `python -m pytest` with the database present.
- Databases and secrets never go in git.
