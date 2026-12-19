"""The CAG tables as loaded into the facility database. These need the built
database and skip without it (CI); run them after `eda/cag/load.py`."""

import os

import duckdb
import pytest

import agent

pytestmark = pytest.mark.skipif(
    not os.path.exists(agent.DB), reason="database not built"
)


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect(agent.DB, read_only=True)
    yield c
    c.close()


def one(con, sql):
    return con.execute(sql).fetchall()[0][0]


def test_every_link_points_at_a_facility_on_the_map(con):
    assert (
        one(
            con,
            """SELECT count(*) FROM cag_facility_link l
                       LEFT JOIN v_facility f USING (facility_uid) WHERE f.facility_uid IS NULL""",
        )
        == 0
    )


def test_every_value_belongs_to_a_known_entity_and_table(con):
    assert (
        one(
            con,
            "SELECT count(*) FROM cag_value v LEFT JOIN cag_entity e USING (entity_id) WHERE e.entity_id IS NULL",
        )
        == 0
    )
    assert (
        one(
            con,
            "SELECT count(*) FROM cag_value v LEFT JOIN cag_table t USING (table_id) WHERE t.table_id IS NULL",
        )
        == 0
    )


def test_a_facility_row_is_claimed_by_at_most_one_audit_facility_of_a_type(con):
    assert (
        one(
            con,
            """SELECT count(*) FROM (
        SELECT l.facility_uid, e.entity_type FROM cag_facility_link l JOIN cag_entity e USING (entity_id)
        GROUP BY 1, 2 HAVING count(*) > 1)""",
        )
        == 0
    )


def test_links_stay_inside_the_state_of_the_report(con):
    assert (
        one(
            con,
            """SELECT count(*) FROM cag_facility_link l JOIN cag_entity e USING (entity_id)
                       JOIN v_facility f USING (facility_uid) WHERE f.state <> e.state""",
        )
        == 0
    )


def test_no_blood_bank_or_pharmacy_row_is_linked(con):
    assert (
        one(
            con,
            """SELECT count(*) FROM cag_facility_link l JOIN v_facility f USING (facility_uid)
                       WHERE f.type_class IN ('BLOOD', 'RETAIL', 'DIAG')""",
        )
        == 0
    )


def test_district_values_carry_an_lgd_code_that_the_facility_list_uses(con):
    assert (
        one(con, "SELECT count(*) FROM v_cag_district WHERE lgd_district_code IS NULL")
        == 0
    )
    missing = one(
        con,
        """SELECT count(DISTINCT d.lgd_district_code) FROM v_cag_district d
                          WHERE d.lgd_district_code NOT IN (SELECT lgd_district_code FROM v_facility
                                                            WHERE lgd_district_code IS NOT NULL)""",
    )
    assert missing == 0


@pytest.mark.parametrize(
    "state, district, expect_name",
    [
        ("CHHATTISGARH", "Balod", "DISTRICT HOSPITAL BALOD"),
        ("CHHATTISGARH", "Bilaspur", None),
        ("ODISHA", "Rayagada", "RAYAGADA"),
        ("ASSAM", "Cachar", "S M DEV CIVIL HOSPITAL"),
    ],
)
def test_the_district_hospital_of_each_study_district_is_on_the_map(
    con, state, district, expect_name
):
    names = [r[0] for r in con.sql(f"""
        SELECT f.name FROM cag_entity e JOIN cag_facility_link l USING (entity_id)
        JOIN v_facility f USING (facility_uid)
        WHERE e.state = '{state}' AND e.district = '{district}' AND e.entity_type = 'DISTRICT_HOSPITAL'
    """).fetchall()]
    assert names, f"no facility row linked for the district hospital of {district}"
    if expect_name:
        assert expect_name in names


def test_the_six_study_districts_have_district_level_values(con):
    got = {r[0] for r in con.sql("""
        SELECT DISTINCT district FROM v_cag_district
        WHERE (state, district) IN (('CHHATTISGARH', 'Bilaspur'), ('CHHATTISGARH', 'Balod'),
                                    ('ODISHA', 'Rayagada'), ('TAMIL NADU', 'Dharmapuri'),
                                    ('TAMIL NADU', 'The Nilgiris'))""").fetchall()}
    assert got == {"Bilaspur", "Balod", "Rayagada", "Dharmapuri", "The Nilgiris"}


def test_the_facility_view_gives_one_row_per_facility_value(con):
    dupes = one(
        con,
        """SELECT count(*) FROM (
        SELECT facility_uid, entity_id, table_id, period, indicator FROM v_cag_facility
        GROUP BY ALL HAVING count(*) > 1)""",
    )
    assert dupes == 0


def test_agent_can_see_the_cag_views():
    assert {"v_cag_facility", "v_cag_district", "v_cag_entity"} <= set(agent.VIEWS)
    for view in ("v_cag_facility", "v_cag_district", "v_cag_entity"):
        assert view in agent.SCHEMA_CARD


def test_card_states_how_many_audit_facilities_are_linked(con):
    linked, total = con.execute(
        """SELECT count(*) FILTER (n_facility_rows > 0), count(*)
                               FROM v_cag_entity WHERE level = 'FACILITY'"""
    ).fetchall()[0]
    assert f"{linked:,} of {total:,}" in agent.SCHEMA_CARD
    tables = one(con, "SELECT count(*) FROM cag_table")
    assert f"{tables} tables" in agent.SCHEMA_CARD


@pytest.mark.parametrize("view", ["v_cag_facility", "v_cag_district", "v_cag_entity"])
def test_card_names_every_column_of_the_cag_views(con, view):
    import re

    columns = [r[0] for r in con.sql(f"DESCRIBE {view}").fetchall()]
    missing = [c for c in columns if not re.search(rf"\b{c}\b", agent.SCHEMA_CARD)]
    assert not missing, f"{view} columns the card never mentions: {missing}"
