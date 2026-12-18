"""Audit entity -> facility_uid. The facility rows are shapes taken from the
merged list: duplicates of one CHC, a neighbour with a longer name, a row filed
under the wrong district, a blood bank named after its hospital."""

from cag import link as K


def fac(uid, name, ftype, district=11, ownership="GOVERNMENT"):
    return {
        "facility_uid": uid,
        "name": name,
        "facility_type": ftype,
        "lgd_district_code": district,
        "ownership": ownership,
    }


def ent(etype, name, district=11, town=""):
    return {
        "entity_id": "E1",
        "entity_type": etype,
        "name_key": name,
        "lgd_district_code": district,
        "town": town,
        "district_name": "Balod",
    }


BALOD = [
    fac("F1", "CHC DONDI LOHARA", "CHC"),
    fac("F2", "community health centre dondi", "CHC"),
    fac("F3", "CHC DONDI", "CHC"),
    fac("F4", "CHC DEORI BANGLA", "CHC"),
    fac("F5", "PHC DONDI", "PHC"),
    fac("F6", "CHC LAWAN", "CHC"),  # really Baloda Bazar, filed under Balod
    fac("F7", "DISTRICT HOSPITAL BALOD", "DISTRICT_HOSPITAL"),
    fac("F8", "DH Balod", "DISTRICT_HOSPITAL"),
    fac(
        "F9", "SPECIALIZED THEREPY CENTER DISTRICT HOSPITAL BALOD", "DISTRICT_HOSPITAL"
    ),
    fac("F10", "District Hospital Blood Centre Balod", "BLOOD_BANK"),
    fac("F11", "Balod Hospital", "HOSPITAL", ownership="PRIVATE_UNSPECIFIED"),
]


def uids(links):
    return sorted(l["facility_uid"] for l in links)


def test_facility_key_drops_the_type_words():
    assert K.facility_key("CHC DONDI LOHARA") == "DONDILOHARA"
    assert K.facility_key("community health centre dondi") == "DONDI"
    assert K.facility_key("DISTRICT HOSPITAL BALOD") == "BALOD"
    assert K.facility_key("GHQH POLLACHI") == "POLLACHI"
    assert K.facility_key("JP Hospital, Pollachi") == "JPPOLLACHI"
    assert K.facility_key("PHC, Puspal (HWC)") == "PUSPAL"


def test_every_duplicate_row_of_a_chc_is_linked():
    links = K.link_entity(ent("CHC", "DONDI"), BALOD, family={11})
    assert uids(links) == ["F2", "F3"]
    assert {l["link_method"] for l in links} == {"district_name_exact"}


def test_a_neighbour_with_a_longer_name_is_not_linked():
    assert "F1" not in uids(K.link_entity(ent("CHC", "DONDI"), BALOD, family={11}))


def test_a_phc_of_the_same_village_is_not_the_chc():
    assert "F5" not in uids(K.link_entity(ent("CHC", "DONDI"), BALOD, family={11}))


def test_a_spelling_variant_in_the_district_is_linked_as_fuzzy():
    links = K.link_entity(ent("CHC", "DEVRIBANGLA"), BALOD, family={11})
    assert [(l["facility_uid"], l["link_method"]) for l in links] == [
        ("F4", "district_name_fuzzy")
    ]
    assert links[0]["name_similarity"] >= 90


def test_a_row_filed_under_another_district_links_only_on_an_exact_unique_name():
    links = K.link_entity(
        ent("CHC", "LAWAN", district=22), BALOD, family={22}, unique_in_state=True
    )
    assert [(l["facility_uid"], l["link_method"]) for l in links] == [
        ("F6", "state_name_exact_other_district")
    ]
    assert (
        K.link_entity(
            ent("CHC", "LAWAN", district=22), BALOD, family={22}, unique_in_state=False
        )
        == []
    )


def test_a_district_hospital_links_to_rows_named_for_the_district_only():
    links = K.link_entity(ent("DISTRICT_HOSPITAL", "BALOD"), BALOD, family={11})
    assert uids(links) == ["F7", "F8"]


def test_a_district_hospital_can_be_known_by_its_town():
    rows = [
        fac("P1", "GHQH POLLACHI", "HOSPITAL", district=5),
        fac("P2", "POLLACHI", "DISTRICT_HOSPITAL", district=5),
        fac("P3", "JP Hospital, Pollachi", "HOSPITAL", district=5, ownership="UNKNOWN"),
        fac("P4", "Pollachi", "HOSPITAL", district=5, ownership="PRIVATE_UNSPECIFIED"),
    ]
    links = K.link_entity(
        ent("DISTRICT_HOSPITAL", "COIMBATORE", district=5, town="POLLACHI"),
        rows,
        family={5},
    )
    assert uids(links) == ["P1", "P2"]


def test_no_candidates_means_no_link():
    assert K.link_entity(ent("PHC", "NOWHERE"), BALOD, family={11}) == []


# --------------------------------------------- rules added after reading the links


def test_a_number_in_the_name_must_agree():
    rows = [fac("B1", "PHC Bhilai", "PHC"), fac("B2", "PHC BHILAI 03", "PHC")]
    assert uids(K.link_entity(ent("PHC", "BHILAI3"), rows, family={11})) == ["B2"]


def test_a_sub_centre_row_is_not_the_phc_of_that_village():
    assert K.facility_key("SHC KAPSI") == "SHCKAPSI"
    assert (
        K.link_entity(ent("PHC", "KAPSI"), [fac("S1", "SHC KAPSI", "PHC")], family={11})
        == []
    )


def test_a_phc_is_never_linked_to_a_row_in_an_unrelated_district():
    """Village names repeat across a state: Karapattu in Tiruvannamalai is not
    the Karapattu filed under Krishnagiri."""
    rows = [fac("K1", "Primary Health Center Karapattu", "PHC", district=99)]
    assert (
        K.link_entity(
            ent("PHC", "KARAPATTU", district=11),
            rows,
            family={11},
            unique_in_state=True,
        )
        == []
    )


# ------------------------------------------- shapes found among the unlinked


def test_facility_key_reads_glued_and_dotted_type_words():
    assert K.facility_key("CHCJAIJAIPUR") == "JAIJAIPUR"
    assert K.facility_key("C.H.C. Bamhnidih") == "BAMHNIDIH"
    assert K.facility_key("PHCMALHAR") == "MALHAR"
    assert (
        K.facility_key("PHULCHUR") == "PHULCHUR"
    )  # a village name, not 'PHC' glued to one


def test_a_bracketed_qualifier_on_a_row_does_not_hide_its_name():
    rows = [fac("S1", "CHC Saja (Block PHC Saja)", "CHC")]
    assert uids(K.link_entity(ent("CHC", "SAJA"), rows, family={11})) == ["S1"]


def test_doubled_vowels_are_the_same_name():
    """ALNAAR is ALNAR; PALNAR is a different village one letter away."""
    rows = [fac("A1", "PHC ALNAR", "PHC")]
    near = K.link_entity(ent("PHC", "ALNAAR"), rows, family={11})
    far = K.link_entity(ent("PHC", "PALNAR"), rows, family={11})
    assert [(l["facility_uid"], l["link_method"]) for l in near] == [
        ("A1", "district_name_folded")
    ]
    assert not far or far[0]["name_similarity"] < near[0]["name_similarity"]


def test_fold():
    assert K.fold("BADEKAKLOOR") == K.fold("BADEKAKLUR")
    assert K.fold("SEEPAT") == K.fold("SEPAT") == K.fold("SIPAT")
    assert K.fold("AASNA") == K.fold("ASNA")
    assert K.fold("DONDI") != K.fold("DONDILOHARA")


def test_a_one_letter_variant_of_a_long_name_is_linked_as_fuzzy():
    rows = [
        fac("V1", "PHC Kharenga", "PHC"),
        fac("V2", "PRIMARY HEALTH CENTER KEREGAON", "PHC"),
    ]
    assert uids(K.link_entity(ent("PHC", "KHARANGA"), rows, family={11})) == ["V1"]
    assert uids(K.link_entity(ent("PHC", "KEREGOAN"), rows, family={11})) == ["V2"]


def test_a_one_letter_variant_of_a_short_name_is_not():
    rows = [fac("R1", "PHC RAIPUR", "PHC")]
    assert K.link_entity(ent("PHC", "RAMPUR"), rows, family={11}) == []


# ---------------------------------------------------------------- colleges


def college(tokens, district=11, sole=False):
    return {
        "entity_id": "E1",
        "entity_type": "MEDICAL_COLLEGE",
        "name_key": "BERHAMPUR",
        "lgd_district_code": district,
        "town": "",
        "tokens": set(tokens),
        "sole_in_district": sole,
    }


MKCG = college(
    {"MAHARAJA", "KRISHNA", "CHANDRA", "GAJAPATI", "BERHAMPUR", "MKCG", "GANJAM"}
)


def test_a_college_row_links_when_all_its_distinctive_words_belong_to_the_college():
    rows = [
        fac("M1", "MKCG MCH", "MEDICAL_COLLEGE", ownership="UNKNOWN"),
        fac("M2", "MKCG Medical College", "MEDICAL_COLLEGE", district=None),
        fac(
            "M3",
            "Maharaja Krishna Chandra Gajapati Medical College, Berhampur",
            "MEDICAL_COLLEGE",
        ),
    ]
    assert uids(K.link_entity(MKCG, rows, family={11})) == ["M1", "M2", "M3"]


def test_another_institution_in_the_same_town_is_not_the_college():
    rows = [
        fac("X1", "AIIMS Berhampur", "MEDICAL_COLLEGE"),
        fac("X2", "GOVERNMENT AYURVED COLLEGE HOSPITAL BERHAMPUR", "MEDICAL_COLLEGE"),
        fac("X3", "PPC-MKCG MCH", "MEDICAL_COLLEGE"),
        fac(
            "X4",
            "Berhampur Medical College",
            "MEDICAL_COLLEGE",
            ownership="PRIVATE_FOR_PROFIT",
        ),
        fac("X5", "AMRIT PHARMACY MKCG", "MEDICAL_COLLEGE"),
    ]
    assert K.link_entity(MKCG, rows, family={11}) == []


def test_a_college_row_filed_under_another_district_needs_more_than_a_place_name():
    rows = [
        fac("Y1", "MKCG Medical College", "MEDICAL_COLLEGE", district=77),
        fac(
            "Y2", "Government Medical College Berhampur", "MEDICAL_COLLEGE", district=77
        ),
    ]
    assert uids(K.link_entity(MKCG, rows, family={11})) == []


def test_a_nameless_government_college_row_is_the_districts_only_college():
    rows = [fac("G1", "GOVERNMENT MEDICAL COLLEGE", "MEDICAL_COLLEGE")]
    assert uids(
        K.link_entity(college({"RAMANATHAPURAM"}, sole=True), rows, family={11})
    ) == ["G1"]
    assert (
        K.link_entity(college({"RAMANATHAPURAM"}, sole=False), rows, family={11}) == []
    )
    nowhere = [
        fac("G2", "Government Medical College", "MEDICAL_COLLEGE", district=None)
    ]
    assert (
        K.link_entity(college({"RAMANATHAPURAM"}, sole=True), nowhere, family={11})
        == []
    )


def test_the_district_hospital_of_the_same_town_is_not_the_college():
    """'DISTRICT HOSPITAL BILASPUR' and 'KEONJHAR DHH' name a place and nothing
    else; the place is also the college's, but the row is the district hospital."""
    cims = dict(college({"BILASPUR", "CIMS", "CHHATTISGARH"}), place={"BILASPUR"})
    rows = [
        fac("D1", "DISTRICT HOSPITAL BILASPUR", "DISTRICT_HOSPITAL"),
        fac("D2", "Bilaspur", "DISTRICT_HOSPITAL"),
        fac("D3", "CIMS BILASPUR", "MEDICAL_COLLEGE"),
        fac("D4", "Government Medical College Bilaspur", "MEDICAL_COLLEGE"),
    ]
    assert uids(K.link_entity(cims, rows, family={11})) == ["D3", "D4"]


def test_a_hospital_known_by_its_town_is_not_every_row_named_for_the_district():
    """Kanniyakumari's DHQH is at Padmanabhapuram. A row named just 'KANYAKUMARI'
    is some hospital in Kanyakumari town; one that says 'district hospital' is it."""
    e = dict(
        ent("DISTRICT_HOSPITAL", "KANNIYAKUMARI", district=5, town="PADHMANABAPURAM"),
        district_keys=["KANYAKUMARI"],
    )  # the district as the appendix spells it
    rows = [
        fac("N1", "KANYAKUMARI", "DISTRICT_HOSPITAL", district=5),
        fac("N2", "PADHMANABAPURAM", "DISTRICT_HOSPITAL", district=5),
        fac(
            "N3",
            "District Headquarters Hospital Kanyakumari",
            "DISTRICT_HOSPITAL",
            district=5,
        ),
    ]
    assert uids(K.link_entity(e, rows, family={5})) == ["N2", "N3"]


def test_any_spelling_of_the_town_is_enough_for_a_hospital_known_by_its_town():
    """Theni's DHQH is at Periyakulam; one appendix spells it Periakulam."""
    e = dict(
        ent("DISTRICT_HOSPITAL", "THENI", district=5, town="PERIYAKULAM"),
        alt_keys=["PERIAKULAM"],
    )
    rows = [
        fac("T1", "PERIAKULAM", "DISTRICT_HOSPITAL", district=5),
        fac("T2", "THENI", "DISTRICT_HOSPITAL", district=5),
    ]
    assert uids(K.link_entity(e, rows, family={5})) == ["T1"]
