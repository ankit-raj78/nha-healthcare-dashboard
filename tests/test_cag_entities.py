"""Audit names -> LGD districts and one entity per real facility. The district
cases use the LGD list in eda/reference, so they are the real codes."""

import pytest

from cag import entities as E


@pytest.fixture(scope="module")
def places():
    return E.Places()


# -------------------------------------------------------------- districts


@pytest.mark.parametrize(
    "state, printed, expected",
    [
        ("CHHATTISGARH", "Balod", "Balod"),
        (
            "CHHATTISGARH",
            "Baloda Bazar",
            "Balodabazar-Bhatapara",
        ),  # an alias already reviewed for v2
        (
            "CHHATTISGARH",
            "Dante - wada",
            "Dakshin Bastar Dantewada",
        ),  # rotated label, wrapped
        ("CHHATTISGARH", "GPM", "Gaurela-Pendra-Marwahi"),
        ("CHHATTISGARH", "Baster", "Bastar"),  # the OPD table's spelling
        ("CHHATTISGARH", "Baikunthpur", "Korea"),  # a DH listed by its town
        ("ODISHA", "Bolangir", "Balangir"),
        ("ODISHA", "Angul", "Anugul"),
        ("ASSAM", "Kamrup M", "Kamrup Metro"),
        ("ASSAM", "Kamrup(M)", "Kamrup Metro"),
        ("ASSAM", "Kamrup R", "Kamrup"),
        ("ASSAM", "Kamrup®", "Kamrup"),
        ("ASSAM", "Karimganj", "Sribhumi"),  # renamed in 2024
        ("ASSAM", "Sibsagar", "Sivasagar"),
        ("TAMIL NADU", "Kanchipuram", "Kancheepuram"),
        (
            "TAMIL NADU",
            "Coimbatore (Pollachi)",
            "Coimbatore",
        ),  # district (town of the DHQH)
        (
            "TAMIL NADU",
            "Nagercoil (Kanyakumari)",
            "Kanniyakumari",
        ),  # ... or town (district)
        ("TAMIL NADU", "Kanyakumari (Padhmanaba- puram)", "Kanniyakumari"),
    ],
)
def test_printed_district_names_resolve_to_lgd(places, state, printed, expected):
    code, name, _ = places.district(state, printed)
    assert name == expected and isinstance(code, int)


@pytest.mark.parametrize("printed", ["State Headquarter", "Other sectors", "Total", ""])
def test_rows_that_are_not_districts_stay_unresolved(places, printed):
    assert places.district("ODISHA", printed)[0] is None


def test_the_same_spelling_in_another_state_is_another_district(places):
    assert (
        places.district("CHHATTISGARH", "Bilaspur")[0]
        != places.district("HIMACHAL PRADESH", "Bilaspur")[0]
    )


# ------------------------------------------------------------------ names


def test_name_key_ignores_case_spacing_and_wrapping():
    assert E.name_key("Dondi lohara") == E.name_key("DONDILOHARA") == "DONDILOHARA"
    assert E.name_key("Velayutha-palayam") == E.name_key("Velayuthapalayam")


def test_split_place():
    assert E.split_place("Coimbatore (Pollachi)") == ("Coimbatore", "Pollachi")
    assert E.split_place("Angul") == ("Angul", "")


def test_place_of_a_college_is_what_follows_the_last_comma():
    assert E.place_of("SCB MCH, Cuttack") == "Cuttack"
    assert (
        E.place_of("Government Thanjavur Medical College Hospital (MCH), Thanjavur")
        == "Thanjavur"
    )
    assert E.place_of("Ambikapur") == "Ambikapur"


def test_type_prefix():
    assert E.type_prefix("DHQH, Cheyyar") == ("DHQH", "Cheyyar")
    assert E.type_prefix("NTKH, Velayutha-palayam") == ("NTKH", "Velayutha-palayam")
    assert E.type_prefix("Cheyyar") == ("", "Cheyyar")


# ----------------------------------------------------------------- sample

UNITS = [
    ("Erode", "Erode (Gandhiji Road)", "Urban PHC"),
    ("Erode", "Erode", "DHQH"),
    ("Erode", "Gobichettipalaiyam Town", "Urban PHC"),
    ("Theni", "Chinnamanur", "NTKH"),
    ("Karur", "Velayuthapalayam", "NTKH"),
    ("Erode", "Modakurchi", "BPHC"),
]


@pytest.mark.parametrize(
    "printed, types, expected",
    [
        ("Erode", ("DHQH", "TKH", "NTKH"), "Erode"),  # the hospital, not the urban PHC
        (
            "Erode",
            ("Urban PHC", "PHC"),
            "Erode (Gandhiji Road)",
        ),  # the PHC table's 'Erode'
        ("Gobichettipalayam", ("Urban PHC",), "Gobichettipalaiyam Town"),
        ("NTKH, Chinnamanaur", ("DHQH", "TKH", "NTKH"), "Chinnamanur"),
        ("NTKH, Velayutha-palayam", ("DHQH", "TKH", "NTKH"), "Velayuthapalayam"),
        ("Modakuruchi", ("BPHC",), "Modakurchi"),
    ],
)
def test_a_sampled_facility_is_found_in_the_audit_list(printed, types, expected):
    assert E.sample_match(printed, UNITS, types)[1] == expected


def test_a_name_not_in_the_audit_list_is_not_forced_onto_it():
    assert E.sample_match("Madurai", UNITS, ("DHQH",)) is None
