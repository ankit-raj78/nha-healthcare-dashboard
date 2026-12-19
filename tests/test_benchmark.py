"""The benchmark measures a build against counts and pairings the matcher never saw."""

import pandas as pd

import benchmark as B

REC = dict(
    source_dataset="NHA",
    lgd_district_code=388,
    facility_type="PHC",
    name_core="DUGLI",
    facility_uid="F1",
    latitude=20.50,
    longitude=81.50,
    geo_trust=True,
)


def records(*rows):
    return pd.DataFrame([{**REC, **r} for r in rows])


# ----------------------------------------------------- name-identified pairs
def test_a_name_found_once_in_each_of_two_sources_is_one_identified_pair():
    p = B.name_identified(
        records({}, {"source_dataset": "PMJAY", "facility_uid": "F2"})
    )
    assert len(p) == 1 and not p["merged"].iloc[0]


def test_the_pair_counts_as_merged_when_both_records_are_one_facility():
    p = B.name_identified(records({}, {"source_dataset": "PMJAY"}))
    assert p["merged"].tolist() == [True]


def test_a_name_a_source_lists_twice_identifies_nothing():
    p = B.name_identified(
        records({}, {"facility_uid": "F3"}, {"source_dataset": "PMJAY"})
    )
    assert p.empty


def test_the_same_name_in_another_district_or_tier_is_not_a_pair():
    p = B.name_identified(
        records(
            {},
            {"source_dataset": "PMJAY", "lgd_district_code": 400},
            {"source_dataset": "NIN", "facility_type": "CHC"},
        )
    )
    assert p.empty


def test_a_name_shorter_than_five_letters_identifies_nothing():
    p = B.name_identified(
        records({"name_core": "KOTA"}, {"name_core": "KOTA", "source_dataset": "PMJAY"})
    )
    assert p.empty


def test_the_chc_file_and_pmgsy_are_one_file_and_are_not_counted_as_a_pair():
    p = B.name_identified(
        records({"source_dataset": "CHC"}, {"source_dataset": "PMGSY"})
    )
    assert p.empty


def test_the_distance_between_the_two_points_is_given_when_both_are_trusted():
    p = B.name_identified(
        records({}, {"source_dataset": "PMJAY", "latitude": 20.50 + 2 / 111.19})
    )
    assert round(p["km"].iloc[0], 1) == 2.0
    q = B.name_identified(records({}, {"source_dataset": "PMJAY", "geo_trust": False}))
    assert pd.isna(q["km"].iloc[0])


# ------------------------------------------------------------ audited counts
def test_the_audited_counts_are_read_from_the_cag_tables():
    a = B.audited().set_index(["state", "facility_type"])["audited"]
    assert a[("CHHATTISGARH", "PHC")] == 776  # Appendix 2.3: all PHCs in the State
    assert a[("CHHATTISGARH", "CHC")] == 172
    assert a[("ODISHA", "SUB_CENTRE")] == 6688  # Appendix 3.1, functional
    assert a[("TAMIL NADU", "PHC")] == 2267


def test_listed_counts_are_facilities_of_that_state_and_type():
    f = pd.DataFrame(
        {
            "state": ["ODISHA", "ODISHA", "ODISHA", "BIHAR"],
            "facility_type": ["PHC", "PHC", "CHC", "PHC"],
        }
    )
    a = pd.DataFrame(
        {
            "state": ["ODISHA", "ODISHA"],
            "facility_type": ["PHC", "SUB_CENTRE"],
            "audited": [3, 9],
        }
    )
    out = B.against_audit(f, a).set_index("facility_type")
    assert out.loc["PHC", "listed"] == 2
    assert out.loc["SUB_CENTRE", "listed"] == 0
    assert out.loc["PHC", "ratio"] == round(2 / 3, 2)
