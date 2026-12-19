"""The agent's schema card is hand-written prose with counts in it. These tests
keep it honest: it must describe the database the agent actually opens.

The database is a build artifact and is not in git, so the checks that need it
skip when it is missing (CI). Run them locally after any rebuild.
"""

import os
import re

import duckdb
import pytest

import agent

needs_db = pytest.mark.skipif(not os.path.exists(agent.DB), reason="database not built")


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect(agent.DB, read_only=True)
    yield c
    c.close()


def _card_numbers():
    """Every 'LABEL 12345' pair in the card, e.g. 'GOVERNMENT 195497'."""
    return {
        (m.group(1), int(m.group(2)))
        for m in re.finditer(r"\b([A-Z][A-Z0-9_]+) (\d{1,7})\b", agent.SCHEMA_CARD)
    }


def test_agent_opens_the_current_build():
    assert os.path.basename(agent.DB) == "facilities_v2.duckdb"


def test_agent_binds_to_the_facility_views():
    assert {"v_facility", "v_source_record"} <= set(agent.VIEWS)


@needs_db
def test_card_states_the_true_row_counts(con):
    facilities = con.execute("SELECT count(*) FROM v_facility").fetchall()[0][0]
    records = con.execute("SELECT count(*) FROM v_source_record").fetchall()[0][0]
    assert f"{facilities:,} rows" in agent.SCHEMA_CARD
    assert f"{records:,} rows" in agent.SCHEMA_CARD


@needs_db
@pytest.mark.parametrize(
    "column, view",
    [
        ("ownership", "v_facility"),
        ("facility_type", "v_facility"),
        ("resolution_status", "v_facility"),
        ("source_dataset", "v_source_record"),
    ],
)
def test_card_enum_counts_match_the_database(con, column, view):
    actual = set(
        con.sql(
            f"SELECT {column}, count(*) FROM {view} WHERE {column} IS NOT NULL GROUP BY 1"
        ).fetchall()
    )
    missing = actual - _card_numbers()
    assert not missing, f"{column}: card is missing or misstates {sorted(missing)}"


@needs_db
@pytest.mark.parametrize("view", ["v_facility", "v_source_record"])
def test_card_names_every_column_of_a_view(con, view):
    columns = [r[0] for r in con.sql(f"DESCRIBE {view}").fetchall()]
    missing = [c for c in columns if not re.search(rf"\b{c}\b", agent.SCHEMA_CARD)]
    assert not missing, f"{view} columns the card never mentions: {missing}"


def test_card_does_not_describe_the_previous_build():
    stale = [
        "323,359",
        "no codebook",
        "clustered to 914",
        'CANNOT answer "which hospitals offer',
    ]
    assert [s for s in stale if s in agent.SCHEMA_CARD] == []


def test_system_prompt_does_not_cite_the_v0_caveat():
    assert "v0" not in agent.SYSTEM.split(agent.SCHEMA_CARD)[0]
