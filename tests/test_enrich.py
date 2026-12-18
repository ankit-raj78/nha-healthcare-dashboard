import enrich as E


# ---------------------------------------------------------------- pincode
def test_pincode_is_read_from_the_tail_of_an_nha_address():
    assert (
        E.extract_pincode("Jail Road, Jorhat East Jorhat, Assam - 785001") == "785001"
    )


def test_pincode_ignores_a_phone_number():
    assert E.extract_pincode("Near bus stand, ph 9876543210, Raipur") is None


def test_pincode_rejects_six_digits_starting_with_zero_or_nine():
    assert E.extract_pincode("Plot 012345, Sector 9") is None
    assert E.extract_pincode("Survey no 912345") is None


def test_pincode_takes_the_last_candidate_when_an_address_has_two():
    assert E.extract_pincode("Old PIN 110001, moved to New Delhi - 110092") == "110092"


def test_pincode_of_missing_address_is_none():
    assert E.extract_pincode(None) is None
    assert E.extract_pincode(float("nan")) is None


# ------------------------------------------------------------- specialties
def test_hbp1_code_string_is_split_deduplicated_and_ordered():
    assert E.parse_specialty_codes("S5, M1, M7, S4, S1, M1", "PMJAY_MS") == [
        "M1",
        "M7",
        "S1",
        "S4",
        "S5",
    ]


def test_hbp1_code_string_tolerates_cghs_stray_commas_and_placeholders():
    assert E.parse_specialty_codes(",S5,S6,", "PMJAY_MS") == ["S5", "S6"]
    assert E.parse_specialty_codes("nan", "PMJAY_MS") == []
    assert E.parse_specialty_codes("-NA-", "PMJAY_MS") == []


def test_nha_specialty_text_maps_back_to_hbp1_codes():
    raw = (
        "Obstetrics & Gynaecology, General Medicine, "
        "Emergency Room Packages (Care requiring less than 12 hrs stay), S8, Opthalmology"
    )
    assert E.parse_specialty_codes(raw, "PMJAY_MS") == ["M1", "M7", "S3", "S4", "S8"]


def test_cghs_two_letter_codes_are_kept_in_their_own_system():
    assert E.parse_specialty_codes("BM,ER,SG,", "CGHS_2L") == ["BM", "ER", "SG"]


def test_unknown_tokens_are_dropped_not_invented():
    assert E.parse_specialty_codes("S1, ZZ, S99", "PMJAY_MS") == ["S1"]


def test_both_code_systems_decode_to_one_specialty_vocabulary():
    assert E.specialty_names(["S5"], "PMJAY_MS") == ["Orthopaedics"]
    assert E.specialty_names(["SB"], "CGHS_2L") == ["Orthopaedics"]
    assert E.specialty_names(["S8", "S9"], "PMJAY_MS") == [
        "Neurosurgery",
        "Interventional Neuroradiology",
    ]


# --------------------------------------------------------------- ownership
def test_bare_private_does_not_claim_a_profit_status():
    assert E.classify_ownership("Private") == "PRIVATE_UNSPECIFIED"


def test_explicit_profit_status_is_kept():
    assert E.classify_ownership("Private (For Profit)") == "PRIVATE_FOR_PROFIT"
    assert E.classify_ownership("Private(Not For Profit)") == "PRIVATE_NOT_FOR_PROFIT"
    assert E.classify_ownership("Charitable/Vol") == "PRIVATE_NOT_FOR_PROFIT"
    assert E.classify_ownership("Govt.") == "GOVERNMENT"


def test_public_tier_with_no_ownership_is_government_by_type():
    assert E.infer_ownership("UNKNOWN", "PHC", "PMGSY") == ("GOVERNMENT", "type_rule")
    assert E.infer_ownership("UNKNOWN", "SUB_CENTRE", "NIN") == (
        "GOVERNMENT",
        "type_rule",
    )


def test_records_from_the_public_phc_and_chc_lists_are_government():
    assert E.infer_ownership("UNKNOWN", "HOSPITAL", "PHC") == (
        "GOVERNMENT",
        "source_rule",
    )


def test_unknown_ownership_of_a_plain_hospital_stays_unknown():
    assert E.infer_ownership("UNKNOWN", "HOSPITAL", "PMGSY") == ("UNKNOWN", "none")


def test_stated_ownership_is_never_overridden_by_inference():
    assert E.infer_ownership("PRIVATE_UNSPECIFIED", "PHC", "NHA") == (
        "PRIVATE_UNSPECIFIED",
        "source",
    )


def test_cluster_prefers_the_specific_private_label_over_bare_private():
    assert (
        E.cluster_ownership(
            ["PRIVATE_UNSPECIFIED", "PRIVATE_NOT_FOR_PROFIT", "UNKNOWN"]
        )
        == "PRIVATE_NOT_FOR_PROFIT"
    )


def test_cluster_of_bare_private_records_stays_unspecified():
    assert (
        E.cluster_ownership(["PRIVATE_UNSPECIFIED", "PRIVATE_UNSPECIFIED"])
        == "PRIVATE_UNSPECIFIED"
    )


def test_cluster_sector_is_decided_by_majority_before_profit_status():
    assert (
        E.cluster_ownership(["GOVERNMENT", "GOVERNMENT", "PRIVATE_NOT_FOR_PROFIT"])
        == "GOVERNMENT"
    )


def test_cluster_with_no_stated_ownership_is_unknown():
    assert E.cluster_ownership(["UNKNOWN", None]) == "UNKNOWN"


# -------------------------------------------------------------------- type
def test_private_general_hospital_is_not_a_district_hospital():
    assert E.refine_type("DISTRICT_HOSPITAL", "PRIVATE_UNSPECIFIED") == "HOSPITAL"
    assert E.refine_type("SUB_DISTRICT_HOSPITAL", "PRIVATE_FOR_PROFIT") == "HOSPITAL"


def test_government_district_hospital_keeps_its_type():
    assert E.refine_type("DISTRICT_HOSPITAL", "GOVERNMENT") == "DISTRICT_HOSPITAL"
    assert E.refine_type("DISTRICT_HOSPITAL", "UNKNOWN") == "DISTRICT_HOSPITAL"


# ------------------------------------------------------- registry sources
def test_blood_bank_registry_row_named_after_its_hospital_is_still_a_blood_bank():
    assert E.registry_type("CDAC_BB", "BLOOD_BANK") == "BLOOD_BANK"
    assert E.registry_type("CDAC_BB", "BLOOD_STORAGE_UNIT") == "BLOOD_STORAGE_UNIT"


def test_other_sources_have_no_forced_type():
    assert E.registry_type("NHA", "Hospital") is None
    assert E.registry_type("PMJAY", None) is None


def test_ownership_sector_groups_the_private_labels():
    assert E.sector("PRIVATE_UNSPECIFIED") == "PRIVATE"
    assert E.sector("PRIVATE_NOT_FOR_PROFIT") == "PRIVATE"
    assert E.sector("GOVERNMENT") == "GOVERNMENT"
    assert E.sector("UNKNOWN") is None


def test_address_key_ignores_case_spacing_and_punctuation():
    assert E.address_key("Plot No. 4807, Awas Vikas") == E.address_key(
        "plot no 4807 awas vikas"
    )
    assert E.address_key(None) is None
    assert E.address_key("  ,, ") is None
