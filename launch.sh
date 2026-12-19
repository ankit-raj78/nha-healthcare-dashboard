#!/usr/bin/env bash
# Launch the researcher dashboard.
#
# With the source CSVs in datasets/, the databases are (re)built from them as
# needed. Without them, which is the case for a fresh clone, the current build
# is downloaded from the published release instead.
set -euo pipefail
cd "$(dirname "$0")"

if [ -d datasets ]; then
  if [ ! -f db/facilities_v0.duckdb ]; then
    echo "Database missing — building it first…"
    .venv/bin/python eda/build_v0.py
  fi

  if [ ! -f db/facilities_v1.duckdb ] || [ db/facilities_v0.duckdb -nt db/facilities_v1.duckdb ]; then
    echo "Resolving entities (v1)…"
    .venv/bin/python eda/build_v1.py
  fi

  # v2 is what the dashboard reads. It takes its facility ids from v1, so v1 is
  # still built first.
  if [ ! -f db/facilities_v2.duckdb ] || [ db/facilities_v1.duckdb -nt db/facilities_v2.duckdb ]; then
    echo "Building v2 (LGD districts, same-source duplicates, specialties)…"
    .venv/bin/python eda/build_v2.py
  fi

  # The CAG audit tables live in the same database. A v2 rebuild drops them, so
  # load them again whenever the database is newer than the last load.
  if [ ! -f exports/cag/README.md ] || [ db/facilities_v2.duckdb -nt exports/cag/README.md ]; then
    echo "Loading CAG audit tables…"
    .venv/bin/python eda/cag/load.py
  fi
elif [ ! -f db/facilities_v2.duckdb ]; then
  echo "No source CSVs here; downloading the published database…"
  .venv/bin/python data_release.py v2
fi

if [ -z "${ANTHROPIC_API_KEY:-}" ] && [ ! -d "$HOME/.config/anthropic" ]; then
  echo "note: ANTHROPIC_API_KEY is not set, so the Ask page is off."
  echo "      Every other page works without it."
  echo
fi

exec .venv/bin/streamlit run dashboard.py "$@"
