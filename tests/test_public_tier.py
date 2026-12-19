"""The v3 public-tier pass. Each test is named for the case it settles.

The cases come from the data: Dhamtari district has 24 PHCs and v2 listed 76,
because NHA, PM-JAY and the PHC file each list the same PHCs and place them
hundreds of metres to kilometres apart.
"""

import numpy as np
import pandas as pd
import pytest

import public_tier as P
import resolve as R

LAT, LON = 20.50, 81.50
BASE = dict(
    source_dataset="NHA",
    name_norm="PHC DUGLI",
    name_core="DUGLI",
    type_canon="PHC",
    state_norm="CHHATTISGARH",
    district_canon="Dhamtari",
    latitude=LAT,
    longitude=LON,
    geo_trust=True,
    sector="GOVERNMENT",
    village_raw=None,
)
NAMELESS = dict(
    source_dataset="PHC", name_norm="PRIMARY HEALTH CENTER", name_core="", sector=None
)


def north(km):
    """A latitude `km` kilometres north of the base point."""
    return LAT + km / 111.19


def frame(*rows):
    return pd.DataFrame([{**BASE, **r} for r in rows])


def named(name, **kw):
    return {"name_norm": f"PHC {name}", "name_core": name, **kw}


def pairs(d, clusters=None):
    """Accepted pairs as sorted (i, j, rule) tuples; every record its own cluster."""
    cid = np.arange(len(d)) if clusters is None else np.asarray(clusters)
    m = P.match(d, cid)
    return sorted(
        (min(i, j), max(i, j), r) for i, j, r in zip(m["i"], m["j"], m["match_rule"])
    )


def a_district(n=30):
    """Enough other facilities around the base point to say where the district is."""
    rng = np.random.default_rng(0)
    return [
        dict(
            type_canon="SUB_CENTRE",
            name_norm=f"SC {k}",
            name_core=f"VILLAGE{k}",
            latitude=LAT + rng.uniform(-0.1, 0.1),
            longitude=LON + rng.uniform(-0.1, 0.1),
        )
        for k in range(n)
    ]


# ------------------------------------------------------------ the same name
def test_one_phc_listed_by_two_sources_two_km_apart_is_one_facility():
    d = frame({}, {"source_dataset": "PMJAY", "latitude": north(2)})
    assert pairs(d) == [(0, 1, "R11_PUBLIC_NAME")]


def test_the_same_village_name_in_another_district_is_another_phc():
    d = frame({}, {"source_dataset": "PMJAY", "district_canon": "Kanker"})
    assert pairs(d) == []


def test_a_phc_and_a_chc_of_one_village_stay_apart():
    d = frame({}, {"source_dataset": "PMJAY", "type_canon": "CHC"})
    assert pairs(d) == []


def test_a_sub_centre_is_outside_this_pass():
    d = frame(
        {"type_canon": "SUB_CENTRE"},
        {"type_canon": "SUB_CENTRE", "source_dataset": "PMJAY"},
    )
    assert pairs(d) == []


def test_a_private_facility_is_not_the_public_one_of_the_same_name():
    d = frame({}, {"source_dataset": "PMJAY", "sector": "PRIVATE"})
    assert pairs(d) == []


# ------------------------------------------- one source listing it twice
def test_one_source_listing_a_phc_twice_two_km_apart_is_one_facility():
    # NHA registers 'PHC KUKREL' and 'PRIMARY HEALTH CENTER KUKREL' 600 m apart.
    d = frame({}, {"latitude": north(2)})
    assert pairs(d) == [(0, 1, "R14_PUBLIC_SAME_SOURCE")]


def test_one_source_listing_a_name_twice_ten_km_apart_is_two_facilities():
    d = frame({}, {"latitude": north(10)})
    assert pairs(d) == []


def test_one_source_listing_a_name_twice_is_left_alone_without_two_good_points():
    d = frame({}, {"latitude": north(2), "geo_trust": False})
    assert pairs(d) == []


def test_one_source_listing_two_spellings_is_left_alone():
    d = frame(named("KACHANA"), named("KACHNA", latitude=north(1)))
    assert pairs(d) == []


def test_a_facility_listed_twice_by_one_source_still_takes_its_partner_elsewhere():
    d = frame(
        {}, {"latitude": north(1)}, {"source_dataset": "PMJAY", "latitude": north(7)}
    )
    found = pairs(d)
    assert (0, 1, "R14_PUBLIC_SAME_SOURCE") in found
    assert [r for *_, r in found].count("R11_PUBLIC_NAME") == 1


def test_a_second_listing_with_no_usable_point_does_not_block_a_partner_nearby():
    # PHC KEREGAON: NHA lists it twice, once with a coordinate in Haryana.
    d = frame(
        {},
        {"geo_trust": False},
        {"source_dataset": "PMJAY", "latitude": north(2.6)},
    )
    assert pairs(d) == [(0, 2, "R11_PUBLIC_NAME")]


def test_the_same_name_forty_km_apart_with_two_good_points_is_left_alone():
    d = frame({}, {"source_dataset": "PMJAY", "latitude": north(40)})
    assert pairs(d) == []


def test_an_untrusted_point_does_not_stand_in_the_way_of_the_name():
    d = frame(
        {}, {"source_dataset": "PMJAY", "latitude": north(40), "geo_trust": False}
    )
    assert pairs(d) == [(0, 1, "R11_PUBLIC_NAME")]


def test_a_point_outside_the_district_does_not_stand_in_the_way_of_the_name():
    # PHC BORAI: NHA's coordinate is 150 km away, in another part of the state.
    d = frame(
        {"source_dataset": "PMJAY"},
        {"latitude": north(150)},
        *a_district(),
    )
    assert pairs(d) == [(0, 1, "R11_PUBLIC_NAME")]


def test_a_name_one_source_lists_twice_goes_to_the_nearer_of_the_two():
    d = frame(
        named("RAMPUR"),
        named("RAMPUR", latitude=north(15)),
        named("RAMPUR", source_dataset="PMJAY", latitude=north(1)),
    )
    assert pairs(d) == [(0, 2, "R11_PUBLIC_NAME")]


def test_a_name_one_source_lists_twice_is_left_alone_when_location_cannot_choose():
    d = frame(
        named("RAMPUR"),
        named("RAMPUR", latitude=north(15)),
        named("RAMPUR", source_dataset="PMJAY", geo_trust=False),
    )
    assert pairs(d) == []


def test_ward_numbers_tell_two_urban_phcs_apart():
    d = frame(
        {"name_norm": "UPHC WARD 4 RAIPUR", "name_core": "WARD RAIPUR"},
        {
            "name_norm": "UPHC WARD 14 RAIPUR",
            "name_core": "WARD RAIPUR",
            "source_dataset": "PMJAY",
        },
    )
    assert pairs(d) == []


def test_a_three_letter_name_is_too_short_to_match_on():
    d = frame(named("KOT"), named("KOT", source_dataset="PMJAY", latitude=north(5)))
    assert pairs(d) == []


def test_records_already_in_one_facility_are_not_paired_again():
    d = frame({}, {"source_dataset": "PMJAY", "latitude": north(2)})
    assert pairs(d, clusters=[7, 7]) == []


# -------------------------------------------------------- spelling variants
def test_spelling_variants_a_kilometre_apart_are_one_phc():
    d = frame(
        named("KACHANA"), named("KACHNA", source_dataset="PMJAY", latitude=north(1))
    )
    assert pairs(d) == [(0, 1, "R12_PUBLIC_SPELLING")]


def test_similar_village_names_ten_km_apart_are_two_phcs():
    d = frame(
        named("RAMPUR"), named("RAMPURA", source_dataset="PMJAY", latitude=north(10))
    )
    assert pairs(d) == []


def test_a_long_name_misspelt_merges_without_a_usable_point():
    d = frame(
        named("KHARAPATHER"),
        named("KHARAPATHAR", source_dataset="PHC", geo_trust=False),
    )
    assert pairs(d) == [(0, 1, "R12_PUBLIC_SPELLING")]


def test_a_short_name_misspelt_does_not_merge_without_a_usable_point():
    d = frame(
        named("KACHANA"), named("KACHNA", source_dataset="PMJAY", geo_trust=False)
    )
    assert pairs(d) == []


def test_a_shared_municipal_prefix_is_not_a_shared_name():
    d = frame(
        named("AMDAVAD MUNICIPAL CORPORATION RANIP"),
        named(
            "AMDAVAD MUNICIPAL CORPORATION VASNA",
            source_dataset="PMJAY",
            geo_trust=False,
        ),
    )
    assert pairs(d) == []


def test_one_word_written_as_two_is_the_same_name():
    d = frame(
        named("DULHINBAZAR"),
        named("DULHIN BAZAR", source_dataset="PMJAY", latitude=north(8)),
    )
    assert pairs(d) == [(0, 1, "R11_PUBLIC_NAME")]


def test_an_exact_partner_wins_over_a_nearer_similar_one():
    d = frame(
        named("RAMPUR"),
        named("RAMPURA", latitude=north(2)),
        named("RAMPUR", source_dataset="PMJAY", latitude=north(1.5)),
    )
    assert pairs(d) == [(0, 2, "R11_PUBLIC_NAME")]


def test_two_differently_named_phcs_a_kilometre_apart_stay_two():
    d = frame(
        named("KHERA"), named("BELGAON", source_dataset="PMJAY", latitude=north(1))
    )
    assert pairs(d) == []


# ------------------------------------------------------- rows with no name
def test_a_nameless_row_joins_the_only_phc_nearby():
    d = frame(
        named("KHERA"),
        named("SIRRI", latitude=north(12)),
        {**NAMELESS, "latitude": north(1)},
    )
    assert pairs(d) == [(0, 2, "R13_PUBLIC_NEAREST")]


def test_a_nameless_row_between_two_phcs_is_left_alone():
    d = frame(
        named("KHERA"),
        named("SIRRI", latitude=north(2.5)),
        {**NAMELESS, "latitude": north(1)},
    )
    assert pairs(d) == []


def test_a_nameless_row_three_km_from_the_nearest_phc_is_left_alone():
    d = frame(named("KHERA"), {**NAMELESS, "latitude": north(3)})
    assert pairs(d) == []


def test_a_nameless_row_with_an_untrusted_point_is_left_alone():
    d = frame(named("KHERA"), {**NAMELESS, "latitude": north(1), "geo_trust": False})
    assert pairs(d) == []


def test_two_nameless_rows_of_one_file_cannot_both_join_one_phc():
    d = frame(
        named("KHERA"),
        {**NAMELESS, "latitude": north(0.5)},
        {**NAMELESS, "latitude": north(1.2)},
    )
    assert pairs(d) == [(0, 1, "R13_PUBLIC_NEAREST")]


def test_a_misspelt_generic_name_counts_as_no_name():
    d = frame(
        named("KHERA"),
        {
            **NAMELESS,
            "name_norm": "PRIMERY HEALTH CENTER",
            "name_core": "PRIMERY",
            "latitude": north(1),
        },
    )
    assert pairs(d) == [(0, 1, "R13_PUBLIC_NEAREST")]


def test_two_misspelt_generic_names_are_not_a_shared_place_name():
    row = {"name_norm": "PRIMERY HEALTH CENTER", "name_core": "PRIMERY"}
    d = frame(row, {**row, "source_dataset": "PHC", "latitude": north(10)})
    assert pairs(d) == []


def test_the_village_names_a_nameless_pmgsy_row():
    d = frame(
        {
            "source_dataset": "PMGSY",
            "type_canon": "CHC",
            "name_norm": "COMMUNITY HEALTH CENTER",
            "name_core": "",
            "village_raw": "Nagri",
        },
        {
            "source_dataset": "NIN",
            "type_canon": "CHC",
            "name_norm": "CHC NAGRI",
            "name_core": "NAGRI",
            "latitude": north(6),
        },
    )
    assert pairs(d) == [(0, 1, "R11_PUBLIC_NAME")]


def test_the_village_does_not_rename_a_row_that_has_a_name():
    d = frame(
        named("KHERA", source_dataset="PMGSY", village_raw="Nagri"),
        named("NAGRI", source_dataset="NIN", latitude=north(6)),
    )
    assert pairs(d) == []


# ---------------------------------------------- facilities v2 already built
def test_a_facility_is_matched_by_any_of_its_records_names():
    d = frame(
        {**NAMELESS},
        named("KHERA", latitude=north(0.05)),
        named("KHERA", source_dataset="PMJAY", latitude=north(6)),
    )
    assert pairs(d, clusters=[0, 0, 1]) == [(1, 2, "R11_PUBLIC_NAME")]


def test_a_facility_that_holds_a_phc_file_row_takes_no_second_one():
    d = frame(
        {**NAMELESS},
        named("KHERA", latitude=north(0.05)),
        {**NAMELESS, "latitude": north(1)},
    )
    assert pairs(d, clusters=[0, 0, 1]) == []


def test_a_facility_whose_records_disagree_on_tier_is_left_out():
    d = frame(
        {},
        {"type_canon": "CHC", "latitude": north(0.05)},
        {"source_dataset": "PMJAY", "latitude": north(2)},
    )
    assert pairs(d, clusters=[0, 0, 1]) == []


def test_the_output_can_be_appended_to_the_pairs_v2_accepted():
    d = frame({}, {"source_dataset": "PMJAY", "latitude": north(2)})
    full = d.assign(
        source_facility_id=None,
        name_strength="MEDIUM",
        type_class="CARE",
        tier=2.0,
        geo_in_bbox=True,
        point_names=1,
        pincode_key=None,
        phone_key=None,
        name_cells=1,
        address_key=None,
    )
    v2 = R.score_pairs(full, np.array([[0, 1]]), same_source="identical", guards=True)
    assert list(P.match(d, np.arange(2)).columns) == list(v2.columns)


def test_the_distance_between_the_two_records_is_reported():
    d = frame({}, {"source_dataset": "PMJAY", "latitude": north(2)})
    assert P.match(d, np.arange(2))["dist_km"].iloc[0] == pytest.approx(2, abs=0.01)


# ------------------------------------------------ where a merged facility is
def positions(d):
    return P.facility_positions(d.assign(facility_uid="F1")).loc["F1"]


def test_points_that_agree_give_their_median():
    p = positions(frame({}, {"source_dataset": "PMJAY", "latitude": north(0.2)}))
    assert p["latitude"] == pytest.approx(north(0.1))


def test_points_that_disagree_give_a_reported_point_not_the_midpoint():
    p = positions(frame({}, {"source_dataset": "PHC", "latitude": north(5)}))
    assert p["latitude"] in (LAT, north(5))


def test_where_two_points_disagree_the_more_reliable_source_is_taken():
    # NHA places 4.1% of its trusted points far outside their district; the PHC file 0.3%.
    p = positions(frame({}, {"source_dataset": "PHC", "latitude": north(5)}))
    assert p["latitude"] == north(5)


def test_two_points_that_agree_outvote_one_that_does_not():
    p = positions(
        frame(
            {"source_dataset": "PHC", "latitude": north(5)},
            {},
            {"source_dataset": "PMJAY", "latitude": north(0.1)},
        )
    )
    assert p["latitude"] in (LAT, north(0.1))


def test_a_point_inside_the_district_is_taken_over_one_far_outside_it():
    d = frame({"source_dataset": "PHC", "latitude": north(150)}, {}, *a_district())
    d["facility_uid"] = ["F1", "F1"] + [f"X{k}" for k in range(len(d) - 2)]
    assert P.facility_positions(d).loc["F1", "latitude"] == LAT


def test_a_facility_with_no_trusted_point_keeps_the_median_of_what_it_has():
    p = positions(
        frame({"geo_trust": False}, {"geo_trust": False, "latitude": north(4)})
    )
    assert p["latitude"] == pytest.approx(north(2))


# ------------------------------------- names that say more than the place
def test_a_hindi_label_is_not_a_place_name():
    # PMGSY, Bulandshahr: 'sub swasth centre' in Safinagar and in Bhagwantpur.
    row = {
        "source_dataset": "PMGSY",
        "name_norm": "SUB SWASTH CENTRE",
        "name_core": "SWASTH",
    }
    d = frame(
        {**row, "village_raw": "safinagar"},
        {**row, "village_raw": "bhagwantpur", "latitude": north(2.2)},
    )
    assert pairs(d) == []


def test_a_village_suffix_tells_two_villages_apart():
    # Jarve Budruk and Jarve Khurd; name_core drops the one-letter suffix.
    d = frame(
        {"name_norm": "PHC JARVE B", "name_core": "JARVE"},
        {
            "name_norm": "PHC JARVE K",
            "name_core": "JARVE",
            "source_dataset": "PMJAY",
            "latitude": north(4),
        },
    )
    assert pairs(d) == []


def test_two_units_in_one_town_told_apart_by_a_letter_stay_two():
    d = frame(
        {"name_norm": "UPHC SIDLAGHATTA A", "name_core": "SIDLAGHATTA"},
        {
            "name_norm": "UPHC SIDLAGHATTA B",
            "name_core": "SIDLAGHATTA",
            "latitude": north(0.08),
        },
    )
    assert pairs(d) == []


def test_a_suffix_on_one_side_only_does_not_stand_in_the_way():
    d = frame(
        {"name_norm": "PHC KHATI TYPE A", "name_core": "KHATI"},
        named("KHATI", source_dataset="PMJAY", latitude=north(0.7)),
    )
    assert pairs(d) == [(0, 1, "R11_PUBLIC_NAME")]


def test_an_ayush_centre_at_a_phc_is_not_the_phc():
    d = frame(
        named("HIRRI"),
        {
            "name_norm": "AYUSH CENTER AYURVED PHC HIRRI",
            "name_core": "HIRRI",
            "source_dataset": "PMJAY",
            "latitude": north(0.2),
        },
    )
    assert pairs(d) == []


def test_two_listings_of_one_ayush_centre_are_still_one():
    row = {"name_norm": "AYURVED PHC KOTHARI", "name_core": "KOTHARI"}
    d = frame(row, {**row, "source_dataset": "PMJAY", "latitude": north(1)})
    assert pairs(d) == [(0, 1, "R11_PUBLIC_NAME")]


def test_a_nameless_phc_row_does_not_join_a_sub_centre_named_for_its_phc():
    # NHA: 'SUB CENTER PIYALA PHC SEEKRI FARIDABAD', typed as a PHC.
    d = frame(
        {
            "name_norm": "SUB CENTER PIYALA PHC SEEKRI",
            "name_core": "PIYALA SEEKRI",
        },
        {**NAMELESS, "latitude": north(0.2)},
    )
    assert pairs(d) == []


def test_a_wellness_centre_and_a_phc_of_one_name_in_one_source_stay_two():
    d = frame(
        {"name_norm": "MOHINI HEALTH AND WELLNESS CENTER", "name_core": "MOHINI"},
        named("MOHINI", latitude=north(2)),
    )
    assert pairs(d) == []


def test_a_name_one_source_gives_to_three_facilities_is_not_a_duplicate():
    # PM-JAY names 39 urban PHCs 'Surat Municipal Commission'.
    row = named("SURAT MUNICIPAL COMMISSION", source_dataset="PMJAY")
    d = frame(row, {**row, "latitude": north(1)}, {**row, "latitude": north(2)})
    assert pairs(d) == []


# ------------------------------- words the cleaned name hides, one source
DH = {"type_canon": "DISTRICT_HOSPITAL"}


def row(name_norm, core, **kw):
    return {"name_norm": name_norm, "name_core": core, **kw}


def test_two_hospitals_of_one_town_told_apart_by_initials_stay_two():
    # NIN lists 'Puri', the district headquarters hospital, and 'I.D.H,Puri',
    # the infectious diseases hospital. Both clean to PURI.
    d = frame(
        row("PURI", "PURI", source_dataset="NIN", **DH),
        row("I D H PURI", "PURI", source_dataset="NIN", latitude=north(1), **DH),
    )
    assert pairs(d) == []


def test_a_ward_called_new_is_not_the_ward_without_it():
    # Ahmedabad has a Ranip urban PHC and a New Ranip urban PHC.
    d = frame(
        row("UPHC NEW RANIP", "RANIP"),
        row("UPHC RANIP", "RANIP", latitude=north(1)),
    )
    assert pairs(d) == []


def test_a_railway_health_unit_is_not_the_phc_of_that_town():
    # RAILWAY is in so many names that name_core drops it.
    d = frame(
        row("DONAKONDA", "DONAKONDA"),
        row("DONAKONDA RAILWAY HEALTH UNIT", "DONAKONDA", latitude=north(0.5)),
    )
    assert pairs(d) == []


def test_a_second_unit_numbered_ii_is_a_second_unit():
    d = frame(
        row("PRIMARY HEALTH CENTRE ASHTI", "ASHTI", source_dataset="PHC"),
        row(
            "PRIMARY HEALTH CENTRE ASHTI II",
            "ASHTI",
            source_dataset="PHC",
            latitude=north(1),
        ),
    )
    assert pairs(d) == []


def test_one_source_writing_a_name_short_and_in_full_is_still_one_facility():
    d = frame(
        row("UPHC MENTADAVEEDHI", "MENTADAVEEDHI"),
        row(
            "URBAN PRIMARY HEALTH CENTRE MENTADAVEEDHI",
            "MENTADAVEEDHI",
            latitude=north(0.2),
        ),
    )
    assert pairs(d) == [(0, 1, "R14_PUBLIC_SAME_SOURCE")]


def test_one_source_adding_a_word_to_one_of_two_rows_means_two_rows():
    d = frame(
        row("PHC KHATI TYPE A", "KHATI"),
        row("PHC KHATI", "KHATI", latitude=north(0.7)),
    )
    assert pairs(d) == []


# ---------------------------- words the cleaned name hides, across sources
def test_a_tb_hospital_is_not_the_general_hospital():
    d = frame(
        row("TB HOSPITAL HISAR", "HISAR", **DH),
        row(
            "GENERAL HOSPITAL HISAR",
            "HISAR",
            source_dataset="NIN",
            latitude=north(1),
            **DH,
        ),
    )
    assert pairs(d) == []


def test_initials_tell_two_district_hospitals_apart_across_sources():
    d = frame(
        row("DISTRICT HOSPITAL PURI", "PURI", **DH),
        row("I D H PURI", "PURI", source_dataset="NIN", latitude=north(1), **DH),
    )
    assert pairs(d) == []


def test_old_and_new_wards_are_two_urban_phcs():
    d = frame(
        row("UPHC OLD KUMBHARWADA", "KUMBHARWADA"),
        row(
            "UPHC NEW KUMBHARWADA",
            "KUMBHARWADA",
            source_dataset="PMJAY",
            latitude=north(1),
        ),
    )
    assert pairs(d) == []


def test_an_urban_phc_is_not_the_block_phc_of_the_same_town():
    d = frame(
        row("NORTH GUWAHATI BPHC", "NORTH GUWAHATI"),
        row(
            "NORTH GUWAHATI URBAN PHC",
            "NORTH GUWAHATI",
            source_dataset="PMJAY",
            latitude=north(1),
        ),
    )
    assert pairs(d) == []


def test_a_new_phc_is_the_phc_of_that_village():
    # Assam's 'New PHC' is a category of PHC, not a place called New.
    d = frame(
        row("BORDUBI NEW PHC", "BORDUBI"),
        row("BORDUBI PHC", "BORDUBI", source_dataset="PHC", latitude=north(1)),
    )
    assert pairs(d) == [(0, 1, "R11_PUBLIC_NAME")]


def test_a_civil_hospital_written_ch_is_the_same_hospital():
    d = frame(
        row("CH BAIJNATH", "BAIJNATH", **DH),
        row(
            "CIVIL HOSPITAL BAIJNATH",
            "BAIJNATH",
            source_dataset="NIN",
            latitude=north(1),
            **DH,
        ),
    )
    assert pairs(d) == [(0, 1, "R11_PUBLIC_NAME")]


def test_a_nameless_tb_hospital_does_not_join_the_district_hospital():
    d = frame(
        row("DISTRICT HOSPITAL HISAR", "HISAR", **DH),
        row("TB HOSPITAL", "", source_dataset="PMGSY", latitude=north(0.5), **DH),
    )
    assert pairs(d) == []


# --------------------------------------------------- which name a facility takes
def test_a_misspelt_generic_name_carries_no_information():
    assert P.informative_length("PRIMERY") == 0
    assert P.informative_length("DUGLI") == 5
    assert P.informative_length("KOT") == 3
    assert P.informative_length("PRIMERY DUGLI") == 5
    assert P.informative_length("") == 0


# ------------------------------------------------ what a row's own name says
def test_a_row_whose_name_says_sub_centre_is_a_sub_centre():
    # NHA's own type column says 'Sub Centre' here; the name rules read 'PHC'.
    assert P.named_kind("PHC", "SUB CENTER PIYALA PHC SEEKRI") == "SUB_CENTRE"
    assert P.named_kind("PHC", "PHC SUB CENTER") == "SUB_CENTRE"
    assert P.named_kind("CHC", "SHC MORASA") == "SUB_CENTRE"
    assert P.named_kind("CHC", "SWASTHYA UPKENDRA") == "SUB_CENTRE"


def test_an_ayush_dispensary_named_for_its_phc_is_ayush():
    assert P.named_kind("PHC", "AYUSH CENTER AYURVED PHC HIRRI") == "AYUSH"
    assert (
        P.named_kind("PHC", "PATTUVAM AYUSH PRIMARY HEALTH CENTRE NHM HOMOEOPATHY")
        == "AYUSH"
    )


def test_a_plain_phc_keeps_its_type():
    assert P.named_kind("PHC", "PHC KHERA") == "PHC"
    assert P.named_kind("PHC", "PHC SIDDHAPUR") == "PHC"
    assert P.named_kind("PHC", "AYUSHMAN BHARAT PHC KHERA") == "PHC"
    assert P.named_kind("PHC", None) == "PHC"


def test_an_ayurvedic_medical_college_is_still_a_medical_college():
    name = "KVG AYURVEDA MEDICAL COLLEGE AND HOSPITAL"
    assert P.named_kind("MEDICAL_COLLEGE", name) == "MEDICAL_COLLEGE"


def test_a_type_outside_the_public_tiers_is_left_alone():
    assert P.named_kind("HOSPITAL", "AYURVEDIC HOSPITAL") == "HOSPITAL"
    assert P.named_kind("WELLNESS_CENTRE", "HWC SUB CENTRE KHERA") == "WELLNESS_CENTRE"


# ------------------------------------------------------------- audit columns
def test_the_audit_columns_say_whether_pincode_and_phone_agree():
    d = frame(
        {"pincode_key": "493773", "phone_key": "9876543210"},
        {
            "source_dataset": "PMJAY",
            "latitude": north(2),
            "pincode_key": "493773",
            "phone_key": "9123456780",
        },
    )
    m = P.match(d, np.arange(2)).iloc[0]
    assert bool(m["same_pincode"]) and not bool(m["same_phone"])


def test_a_missing_pincode_does_not_agree_with_a_missing_pincode():
    d = frame(
        {"pincode_key": None},
        {"source_dataset": "PMJAY", "latitude": north(2), "pincode_key": None},
    )
    assert not bool(P.match(d, np.arange(2))["same_pincode"].iloc[0])


# ---------------------------------------------- the merged facility's own row
def test_a_chc_merged_with_a_hospital_named_without_its_tier_is_a_chc():
    # CHC Tumgaon: NHA and NIN call it a CHC; the CHC file itself calls it
    # 'Govt Community Hospital Tumgaon', which the name rules type as a hospital.
    assert P.TYPE_RANK["CHC"] > P.TYPE_RANK["HOSPITAL"]


def test_no_other_type_changes_its_place_in_the_order():
    import homogenize as H

    def others(rank):
        return [t for t in sorted(rank, key=rank.get) if t not in ("CHC", "HOSPITAL")]

    assert others(P.TYPE_RANK) == others(H.TYPE_RANK)
    assert P.TYPE_RANK["HOSPITAL"] > P.TYPE_RANK["PHC"]
    assert P.TYPE_RANK["CHC"] < P.TYPE_RANK["SUB_DISTRICT_HOSPITAL"]


def test_the_place_name_most_records_use_outvotes_an_odd_longer_one():
    # CHC Darbha: three sources write DARBHA, PMGSY writes 'csc darbha'.
    uid = pd.Series(["F1", "F1", "F1", "F1", "F2"])
    core = pd.Series(["DARBHA", "DARBHA", "CSC DARBHA", "", "DARBHA"])
    assert P.name_votes(uid, core).tolist() == [2, 2, 1, 0, 1]


def test_a_name_with_a_misspelt_facility_word_is_not_a_clean_name():
    # 'PRIMRY HEALTH CENTER KHADGAON' and 'PHC Khadgaon' name one place; where
    # nothing else separates them the facility takes the one spelt cleanly.
    assert not P.is_clean_name("PRIMRY KHADGAON")
    assert P.is_clean_name("KHADGAON")
    assert not P.is_clean_name("")
