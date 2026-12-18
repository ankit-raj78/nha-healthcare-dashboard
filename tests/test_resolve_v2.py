import numpy as np
import pandas as pd

import resolve as R

BASE = dict(
    source_dataset="NHA",
    source_facility_id=None,
    name_norm="JORHAT MEDICAL COLLEGE AND HOSPITAL",
    name_core="JORHAT COLLEGE",
    name_strength="STRONG",
    state_norm="ASSAM",
    district_canon="JORHAT",
    type_canon="MEDICAL_COLLEGE",
    type_class="CARE",
    tier=6.0,
    latitude=26.742343,
    longitude=94.194870,
    geo_trust=False,
    geo_in_bbox=True,
    point_names=1,
    pincode_key=None,
    phone_key=None,
    sector=None,
    name_cells=1,
    address_key=None,
)
PAIR = np.array([[0, 1]])


def two(a=None, b=None):
    """Two records that differ from BASE only by the overrides given."""
    return pd.DataFrame([{**BASE, **(a or {})}, {**BASE, **(b or {})}])


def rule(d, **kw):
    return R.score_pairs(d, PAIR, **kw)["match_rule"].iloc[0]


# ------------------------------------------------------- v1 behaviour is kept
def test_by_default_two_records_from_one_source_never_merge():
    assert (
        rule(two({"source_facility_id": "NHA:1"}, {"source_facility_id": "NHA:1"}))
        == ""
    )


# ------------------------------------------------------------ same-source id
def test_one_source_listing_the_same_facility_id_twice_is_one_facility():
    d = two(
        {"source_facility_id": "NHA:417801", "name_norm": "A"},
        {"source_facility_id": "NHA:417801", "name_norm": "B"},
    )
    assert rule(d, same_source="identical") == "R0_SAME_ID"


def test_missing_facility_ids_are_not_equal_to_each_other():
    d = two({"name_norm": "A HOSPITAL"}, {"name_norm": "B HOSPITAL"})
    assert rule(d, same_source="identical") == ""


# ------------------------------------------------------ identical name, same point
def test_identical_strong_name_at_one_point_merges_even_where_the_point_is_shared():
    d = two({"source_facility_id": "NHA:1"}, {"source_facility_id": "NHA:2"})
    assert rule(d, same_source="identical") == "R9_IDENTICAL_STRONG"


def test_identical_name_300_metres_apart_does_not_merge_within_a_source():
    d = two({}, {"latitude": 26.745043})
    assert rule(d, same_source="identical") == ""


def test_similar_but_not_identical_names_at_one_point_stay_apart_within_a_source():
    d = two(
        {"name_norm": "HEALTH WELLNESS CENTRE VAHEVAL 1"},
        {"name_norm": "HEALTH WELLNESS CENTRE VAHEVAL 2"},
    )
    assert rule(d, same_source="identical") == ""


def test_identical_name_in_two_districts_does_not_merge():
    d = two({}, {"district_canon": "GOLAGHAT"})
    assert rule(d, same_source="identical") == ""


def test_identical_name_with_different_types_does_not_merge():
    d = two({}, {"type_canon": "HOSPITAL", "tier": np.nan})
    assert rule(d, same_source="identical") == ""


def test_identical_name_across_hard_type_classes_does_not_merge():
    d = two({}, {"type_canon": "BLOOD_BANK", "type_class": "BLOOD", "tier": np.nan})
    assert rule(d, same_source="identical") == ""


def test_generic_name_never_merges_on_identity_alone():
    weak = {
        "name_norm": "PRIMARY HEALTH CENTRE",
        "name_core": "",
        "name_strength": "WEAK",
        "type_canon": "PHC",
        "tier": 2.0,
    }
    assert rule(two(weak, weak), same_source="identical") == ""


def test_one_word_name_merges_at_a_point_that_few_names_share():
    medium = {
        "name_norm": "RAMPURA",
        "name_core": "RAMPURA",
        "name_strength": "MEDIUM",
        "type_canon": "SUB_CENTRE",
        "tier": 1.0,
        "point_names": 2,
    }
    assert rule(two(medium, medium), same_source="identical") == "R10_IDENTICAL_MEDIUM"


def test_one_word_name_does_not_merge_on_a_stacked_centroid():
    stacked = {
        "name_norm": "RAMPURA",
        "name_core": "RAMPURA",
        "name_strength": "MEDIUM",
        "type_canon": "SUB_CENTRE",
        "tier": 1.0,
        "point_names": 40,
    }
    assert rule(two(stacked, stacked), same_source="identical") == ""


def test_coordinates_outside_india_are_not_a_shared_point():
    off = {"latitude": 0.0, "longitude": 0.0, "geo_in_bbox": False}
    assert rule(two(off, off), same_source="identical") == ""


# ------------------------------------------------- the fuzzy rules are unchanged
def test_cross_source_fuzzy_rule_still_applies():
    d = two(
        {"geo_trust": True},
        {
            "geo_trust": True,
            "source_dataset": "NIN",
            "name_norm": "JORHAT MEDICAL COLLEGE",
        },
    )
    assert rule(d, same_source="identical") == "R2_SAME_POINT"


def test_fuzzy_rules_stay_closed_to_pairs_from_one_source():
    d = two(
        {"geo_trust": True}, {"geo_trust": True, "name_norm": "JORHAT MEDICAL COLLEGE"}
    )
    assert rule(d, same_source="identical") == ""


# ------------------------------------------------------------------ blocking
def _block_frame(rows):
    return pd.DataFrame(
        [
            {
                **BASE,
                "name_norm": "RAO NURSING HOME",
                "name_core": "RAO",
                "name_strength": "WEAK",
                **r,
            }
            for r in rows
        ]
    )


def test_same_name_at_an_untrusted_point_is_only_proposed_by_the_new_pass():
    d = _block_frame([{}, {}])
    assert len(R.candidate_pairs(d)[0]) == 0
    assert R.candidate_pairs(d, same_point=True)[0].tolist() == [[0, 1]]


def test_same_name_a_few_metres_apart_is_proposed_across_a_cell_edge():
    d = _block_frame(
        [{"latitude": 26.74249}, {"latitude": 26.74251}]
    )  # 2 m apart, either side of .7425
    assert R.candidate_pairs(d, same_point=True)[0].tolist() == [[0, 1]]


def test_repeated_source_id_is_proposed_whatever_the_names_and_points():
    d = _block_frame(
        [
            {"source_facility_id": "NHA:9", "name_norm": "A", "latitude": 10.0},
            {"source_facility_id": "NHA:9", "name_norm": "B", "latitude": 20.0},
        ]
    )
    assert R.candidate_pairs(d, same_point=True)[0].tolist() == [[0, 1]]


# ------------------------------------------------------------- stable ids
def test_unchanged_facility_keeps_its_id():
    uid, _ = R.inherit_uids(
        np.array([7, 7, 9]), np.array(["F0000005", "F0000005", "F0000008"])
    )
    assert uid.tolist() == ["F0000005", "F0000005", "F0000008"]


def test_merged_facilities_keep_the_lower_id_and_the_crosswalk_maps_both():
    uid, xw = R.inherit_uids(np.array([1, 1]), np.array(["F0000005", "F0000003"]))
    assert uid.tolist() == ["F0000003", "F0000003"]
    assert dict(zip(xw["prev_facility_uid"], xw["facility_uid"])) == {
        "F0000005": "F0000003",
        "F0000003": "F0000003",
    }


def test_split_facility_keeps_its_id_on_the_larger_part_and_the_rest_is_new():
    uid, xw = R.inherit_uids(np.array([1, 1, 2]), np.array(["F0000005"] * 3))
    assert uid.tolist() == ["F0000005", "F0000005", "F0000006"]
    assert sorted(xw.loc[xw["prev_facility_uid"] == "F0000005", "facility_uid"]) == [
        "F0000005",
        "F0000006",
    ]


def test_records_with_no_previous_id_get_new_ids_after_the_highest_existing_one():
    uid, _ = R.inherit_uids(
        np.array([1, 2, 2]), np.array(["F0000041", None, None], dtype=object)
    )
    assert uid.tolist() == ["F0000041", "F0000042", "F0000042"]


def test_every_cluster_gets_exactly_one_id_and_no_id_is_shared():
    cluster = np.array([1, 1, 2, 2, 3, 4])
    prev = np.array(
        ["F0000001", "F0000002", "F0000002", "F0000003", "F0000003", None], dtype=object
    )
    uid, _ = R.inherit_uids(cluster, prev)
    per_cluster = pd.Series(uid).groupby(cluster).nunique()
    assert (per_cluster == 1).all()
    assert pd.Series(uid).groupby(cluster).first().is_unique


# ------------------------------------------- stacked points need more than a name
STACKED = {
    "name_norm": "SHIVA SHAKTI MEDICAL AND GENERAL STORES",
    "name_core": "SHIVA SHAKTI",
    "type_canon": "PHARMACY",
    "type_class": "RETAIL",
    "tier": np.nan,
    "point_names": 60,
    "district_canon": "KALABURAGI",
}


def test_identical_name_on_a_stacked_point_with_different_pincodes_stays_apart():
    d = two({**STACKED, "pincode_key": "585101"}, {**STACKED, "pincode_key": "585313"})
    assert rule(d, same_source="identical") == ""


def test_identical_name_on_a_stacked_point_with_one_pincode_merges():
    d = two({**STACKED, "pincode_key": "585101"}, {**STACKED, "pincode_key": "585101"})
    assert rule(d, same_source="identical") == "R9_IDENTICAL_STRONG"


def test_identical_name_on_a_stacked_point_with_no_pincode_stays_apart():
    assert rule(two(STACKED, STACKED), same_source="identical") == ""


# ------------------------------------------------ a number in a name is identity
def _sectors(a, b, **shared):
    base = {
        "geo_trust": False,
        "geo_in_bbox": False,
        "latitude": np.nan,
        "longitude": np.nan,
        "type_canon": "DISPENSARY",
        "tier": np.nan,
        "district_canon": "CHANDIGARH",
        "name_core": "CIVIL SECTOR CHANDIGARH",
        "pincode_key": "160019",
        **shared,
    }
    return two(
        {**base, "name_norm": a}, {**base, "name_norm": b, "source_dataset": "NIN"}
    )


def test_names_differing_only_by_a_number_merged_before_the_guard():
    d = _sectors(
        "CIVIL DISPENSARY SECTOR 19 CHANDIGARH", "CIVIL DISPENSARY SECTOR 37 CHANDIGARH"
    )
    assert rule(d) == "R7_NAME_DIST"  # the v1 behaviour this guard exists to stop


def test_names_differing_only_by_a_number_do_not_merge():
    d = _sectors(
        "CIVIL DISPENSARY SECTOR 19 CHANDIGARH", "CIVIL DISPENSARY SECTOR 37 CHANDIGARH"
    )
    assert rule(d, guards=True) == ""


def test_names_with_the_same_number_still_merge():
    d = _sectors(
        "CIVIL DISPENSARY SECTOR 19 CHANDIGARH", "CIVIL DISPENSARY SECTOR 19 CHANDIGARH"
    )
    assert rule(d, guards=True) == "R7_NAME_DIST"


def test_number_on_one_side_only_does_not_merge():
    d = _sectors(
        "CIVIL DISPENSARY SECTOR 19 CHANDIGARH", "CIVIL DISPENSARY SECTOR CHANDIGARH"
    )
    assert rule(d, guards=True) == ""


def test_digits_inside_a_word_are_not_a_number():
    d = _sectors(
        "CIVIL DISPENSARY 24X7 SECTOR CHANDIGARH", "CIVIL DISPENSARY SECTOR CHANDIGARH"
    )
    assert rule(d, guards=True) == "R7_NAME_DIST"


# ----------------------------------- a nameless private facility is not a magnet
def _near(a, b):
    """Two records 60 m apart with trusted coordinates, from different sources."""
    base = {"geo_trust": True, "tier": np.nan, "type_canon": "HOSPITAL"}
    return two(
        {**base, **a}, {**base, "source_dataset": "PMJAY", "latitude": 26.742883, **b}
    )


CARE = {"name_norm": "CARE HOSPITAL", "name_core": "", "name_strength": "WEAK"}
EYENOVA = {
    "name_norm": "EYENOVA HOSPITAL",
    "name_core": "EYENOVA",
    "name_strength": "MEDIUM",
}


def test_generic_named_private_hospital_absorbed_its_neighbour_before_the_guard():
    assert rule(_near(CARE, EYENOVA)) == "R5_GEO_GENERIC"  # the v1 behaviour


def test_generic_named_private_hospital_does_not_absorb_a_differently_named_neighbour():
    assert rule(_near(CARE, EYENOVA), guards=True) == ""


def test_two_spellings_of_one_generic_private_name_still_merge():
    lifecare = {
        "name_norm": "LIFE CARE HOSPITAL",
        "name_core": "",
        "name_strength": "WEAK",
    }
    lifecare2 = {
        "name_norm": "LIFE CARE HOSPITALS",
        "name_core": "",
        "name_strength": "WEAK",
    }
    assert rule(_near(lifecare, lifecare2), guards=True) == "R5_GEO_GENERIC"


def test_nameless_public_tier_record_still_merges_with_its_named_twin():
    phc = {"type_canon": "PHC", "tier": 2.0}
    nameless = {
        **phc,
        "name_norm": "PRIMARY HEALTH CENTRE",
        "name_core": "",
        "name_strength": "WEAK",
    }
    named = {
        **phc,
        "name_norm": "PHC HARAGADDE",
        "name_core": "HARAGADDE",
        "name_strength": "STRONG",
    }
    assert rule(_near(nameless, named), guards=True) == "R5_GEO_GENERIC"


# ------------------------- without coordinates, a clinic is not the hospital next door
def _no_geo(a, b):
    base = {
        "geo_trust": False,
        "geo_in_bbox": False,
        "latitude": np.nan,
        "longitude": np.nan,
        "tier": np.nan,
        "district_canon": "DAKSHINA KANNADA",
        "name_core": "DHANVANTHARI",
    }
    return two({**base, **a}, {**base, "source_dataset": "PMJAY", **b})


CLINIC = {"name_norm": "DHANVANTHARI CLINIC", "type_canon": "CLINIC"}
HOSP = {"name_norm": "DHANVANTHARI HOSPITAL", "type_canon": "HOSPITAL"}


def test_same_core_name_but_clinic_and_hospital_merged_before_the_guard():
    assert rule(_no_geo(CLINIC, HOSP)) == "R7_NAME_DIST"  # the v1 behaviour


def test_same_core_name_but_clinic_and_hospital_do_not_merge_without_coordinates():
    assert rule(_no_geo(CLINIC, HOSP), guards=True) == ""


def test_same_core_name_and_same_type_still_merge_without_coordinates():
    assert rule(_no_geo(HOSP, HOSP), guards=True) == "R7_NAME_DIST"


def test_an_untyped_record_is_compatible_with_any_type():
    untyped = {"name_norm": "DHANVANTHARI", "type_canon": "UNKNOWN"}
    assert rule(_no_geo(untyped, HOSP), guards=True) == "R7_NAME_DIST"


# ------------------------------------------------ what the review pass exposed
GOV_HOSP = {
    "name_norm": "GOVERNMENT HOSPITAL SHOLINGHUR",
    "name_core": "SHOLINGHUR HEALTH",
    "sector": "GOVERNMENT",
}
KS_HOSP = {
    "name_norm": "K S HOSPITAL SHOLINGHUR",
    "name_core": "SHOLINGHUR HEALTH",
    "sector": "PRIVATE",
}


def test_a_government_and_a_private_facility_merged_before_the_guard():
    assert rule(_near(GOV_HOSP, KS_HOSP)) == "R3_GEO_NAME"


def test_a_government_and_a_private_facility_are_never_the_same():
    assert rule(_near(GOV_HOSP, KS_HOSP), guards=True) == ""


def test_unknown_ownership_does_not_block_a_merge():
    assert (
        rule(_near(GOV_HOSP, {**KS_HOSP, "sector": None}), guards=True) == "R3_GEO_NAME"
    )


def test_records_filed_under_different_states_do_not_merge_on_a_shared_coordinate():
    a = {
        "name_norm": "PRIMARY HEALTH CENTER KAGATHUR",
        "name_core": "KAGATHUR",
        "type_canon": "PHC",
        "tier": 2.0,
    }
    b = {
        "name_norm": "PRIMARY HEALTH CENTRE KADATHUR",
        "name_core": "KADATHUR",
        "type_canon": "PHC",
        "tier": 2.0,
        "state_norm": "TAMIL NADU",
        "latitude": 26.742343,
    }
    d = _near(a, b)
    assert rule(d) == "R2_SAME_POINT"
    assert rule(d, guards=True) == ""


def test_wellness_centre_is_not_the_chc_of_the_same_village():
    hwc = {
        "name_norm": "HWC KOT SANTOKH RAI",
        "name_core": "KOT SANTOKH RAI",
        "type_canon": "WELLNESS_CENTRE",
    }
    chc = {
        "name_norm": "CHC KOT SANTOKH RAI",
        "name_core": "KOT SANTOKH RAI",
        "type_canon": "CHC",
        "tier": 3.0,
    }
    assert rule(_near(hwc, chc)) == "R3_GEO_NAME"
    assert rule(_near(hwc, chc), guards=True) == ""


def test_wellness_centre_is_still_the_phc_of_the_same_village():
    hwc = {
        "name_norm": "HWC KOT SANTOKH RAI",
        "name_core": "KOT SANTOKH RAI",
        "type_canon": "WELLNESS_CENTRE",
    }
    phc = {
        "name_norm": "PHC KOT SANTOKH RAI",
        "name_core": "KOT SANTOKH RAI",
        "type_canon": "PHC",
        "tier": 2.0,
    }
    assert rule(_near(hwc, phc), guards=True) == "R3_GEO_NAME"


def test_a_dispensary_is_not_the_phc_it_shares_a_place_name_with():
    disp = {
        "name_norm": "THALAYAZHAM GOVERNMENT HOMOEO DISPENSARY",
        "name_core": "THALAYAZHAM KERALA",
        "type_canon": "DISPENSARY",
    }
    phc = {
        "name_norm": "THALAYAZHAM PRIMARY HEALTH CENTER",
        "name_core": "THALAYAZHAM KERALA",
        "type_canon": "PHC",
        "tier": 2.0,
    }
    assert rule(_near(disp, phc)) == "R3_GEO_NAME"
    assert rule(_near(disp, phc), guards=True) == ""


def test_a_hospital_named_without_its_tier_can_still_be_the_chc():
    hosp = {
        "name_norm": "GOVERNMENT HOSPITAL ALANGULAM",
        "name_core": "ALANGULAM TENKASI",
        "type_canon": "HOSPITAL",
    }
    chc = {
        "name_norm": "CHC ALANGULAM",
        "name_core": "ALANGULAM TENKASI",
        "type_canon": "CHC",
        "tier": 3.0,
    }
    assert rule(_near(hosp, chc), guards=True) == "R3_GEO_NAME"


def test_an_untyped_record_does_not_merge_with_a_blood_bank():
    centre = {
        "name_norm": "RAMA DEVI MEDICAL CENTRE",
        "name_core": "RAMA DEVI",
        "type_canon": "UNKNOWN",
        "type_class": None,
    }
    bank = {
        "name_norm": "RAMA DEVI MEDICAL CENTRE BLOOD BANK",
        "name_core": "RAMA DEVI",
        "type_canon": "BLOOD_BANK",
        "type_class": "BLOOD",
    }
    assert rule(_near(centre, bank)) == "R3_GEO_NAME"
    assert rule(_near(centre, bank), guards=True) == ""


CHAIN = {
    "name_norm": "APOLLO PHARMACY UNIT OF APOLLO PHARMACIES LIMITED",
    "name_core": "APOLLO UNIT LIMITED",
    "type_canon": "PHARMACY",
    "type_class": "RETAIL",
    "tier": np.nan,
    "point_names": 60,
    "district_canon": "HYDERABAD",
    "pincode_key": "500001",
    "name_cells": 40,
}


def test_chain_outlets_on_a_stacked_point_do_not_merge_on_name_and_pincode():
    d = two(
        {**CHAIN, "address_key": "SHOP 4 ABIDS"},
        {**CHAIN, "address_key": "12 KOTI MAIN ROAD"},
    )
    assert rule(d, same_source="identical", guards=True) == ""


def test_chain_name_registered_twice_at_one_address_still_merges():
    d = two(
        {**CHAIN, "address_key": "SHOP 4 ABIDS"},
        {**CHAIN, "address_key": "SHOP 4 ABIDS"},
    )
    assert rule(d, same_source="identical", guards=True) == "R9_IDENTICAL_STRONG"


def test_a_name_found_in_one_place_merges_on_name_and_pincode_as_before():
    local = {**CHAIN, "name_cells": 1}
    d = two(
        {**local, "address_key": "SHOP 4 ABIDS"},
        {**local, "address_key": "12 KOTI MAIN ROAD"},
    )
    assert rule(d, same_source="identical", guards=True) == "R9_IDENTICAL_STRONG"
