"""Turning rows of cells into records: which rows are data, what a cell's value
is, and what happens to a merged label at a page break. Each case is a shape
that occurs in the CAG appendices.
"""

import pytest

from cag import reshape as R
from cag.lattice import Row


def row(cells, top=100.0, box_tops=None):
    """A lattice row. box_tops lets one cell's box start above the row, the way
    a merged cell does."""
    tops = box_tops or [top] * len(cells)
    boxes = [(10.0 * i, t, 10.0 * i + 10, top + 15) for i, t in enumerate(tops)]
    return Row(top, top + 15, list(cells), boxes)


SPEC = R.Spec(
    id="X-1",
    report="X",
    label="Appendix 1",
    pages=(1, 2),
    level="FACILITY",
    entity_type="CHC",
    ncols=5,
    key=0,
    name=2,
    district=1,
    carry=(1,),
    cols={3: "mo.sanctioned", 4: "mo.vacancy_pct"},
    total="total",
)


# ----------------------------------------------------------------- values


@pytest.mark.parametrize(
    "text, expected",
    [
        ("18", 18),
        ("-5", -5),
        ("1,234", 1234),
        ("25412408", 25412408),
        ("- 117", -117),  # a narrow cell wraps the minus sign onto its own line
        ("- 120 0", -1200),  # ... and then the digits
        ("(-) 4", -4),
        ("(+)3", 3),
    ],
)
def test_integers_are_read_through_the_way_the_page_wraps_them(text, expected):
    assert R.parse_value(text, "int") == (expected, True)


@pytest.mark.parametrize(
    "text", ["", "-", "--", "NA", "N.A.", "Nil", "nil", "NIL", "—"]
)
def test_a_dash_or_nil_is_a_missing_value_not_a_failure(text):
    assert R.parse_value(text, "int") == (None, True)


def test_text_in_a_number_column_is_reported_not_guessed():
    assert R.parse_value("Regular", "int") == (None, False)


def test_a_decimal_in_an_integer_column_is_kept_as_a_number():
    assert R.parse_value("32.29", "int") == (32.29, True)


def test_percent_signs_are_dropped():
    assert R.parse_value("61 %", "num") == (61, True)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Yes", 1),
        ("No", 0),
        ("YES", 1),
        ("no", 0),
        ("Available", 1),
        ("Not available", 0),
        ("Not Available", 0),
        ("Y", 1),
        ("N", 0),
        ("√", 1),
        ("×", 0),
    ],
)
def test_yes_no_cells(text, expected):
    assert R.parse_value(text, "yn") == (expected, True)


def test_text_columns_are_kept_as_printed():
    assert R.parse_value("  Level  II ", "text") == ("Level II", True)


def test_kind_follows_the_indicator_name():
    assert R.kind_of("specialist.vacancy_pct") == "num"
    assert R.kind_of("opd.general_surgery") == "int"
    assert R.kind_of("opd.general_surgery:yn") == "yn"
    assert R.kind_of("remarks:text") == "text"


# ------------------------------------------------------------------- rows


def test_only_rows_with_a_serial_number_are_data():
    pages = [
        (
            1,
            [
                row(["S. No.", "District", "CHC", "SS", "vacancy per cent"], 80),
                row(["1", "Balod", "Dondi", "5", "60"], 100),
                row(["2", "Balod", "Gurur", "6", "-50"], 115),
            ],
        )
    ]
    records, totals, problems = R.select(SPEC, pages)
    assert [(r.serial, r.district, r.name) for r in records] == [
        ("1", "Balod", "Dondi"),
        ("2", "Balod", "Gurur"),
    ]
    assert totals == [] and problems == []


def test_rows_of_another_shape_are_not_data():
    pages = [
        (
            1,
            [
                row(["S. No.", "District", "Specialist"], 80),
                row(["1", "Balod", "Dondi", "5", "60"], 100),
            ],
        )
    ]
    records, _, _ = R.select(SPEC, pages)
    assert len(records) == 1


def test_the_total_row_is_set_aside():
    pages = [
        (
            1,
            [
                row(["1", "Balod", "Dondi", "5", "60"], 100),
                row(["", "", "Total", "5", "60"], 115),
            ],
        )
    ]
    records, totals, _ = R.select(SPEC, pages)
    assert len(records) == 1
    assert totals[0].cells[3] == "5"


def test_a_total_row_with_merged_label_cells_is_still_found():
    # the CHC roster merges serial, district and name into one 'Total' cell
    pages = [
        (
            1,
            [
                row(["1", "Balod", "Dondi", "5", "60"], 100),
                row(["Total", "5", "60"], 115),
            ],
        )
    ]
    records, totals, _ = R.select(SPEC, pages)
    assert len(records) == 1 and len(totals) == 1


def test_a_district_cell_merged_into_the_header_carries_the_last_district():
    """At a page break Word prints the district once, on the first page. On the
    next page the cell is blank and, with no border under the header, its box
    runs up into the header cell — so its text reads 'District'."""
    page1 = [row(["19", "Bastar", "Bastar", "3", "67"], 500)]
    page2 = [
        row(["S. No.", "District", "CHC", "SS", "vacancy per cent"], 60),
        row(
            ["20", "District", "Bakawand", "2", "50"],
            100,
            box_tops=[100, 40, 100, 100, 100],
        ),
        row(
            ["21", "District", "Tokapal", "2", "50"],
            115,
            box_tops=[115, 40, 115, 115, 115],
        ),
        row(["22", "Bemetara", "Saja", "0", "0"], 130),
    ]
    records, _, _ = R.select(SPEC, [(1, page1), (2, page2)])
    assert [r.district for r in records] == ["Bastar", "Bastar", "Bastar", "Bemetara"]


def test_a_district_that_starts_a_page_is_not_overwritten():
    page1 = [row(["19", "Bastar", "Bastar", "3", "67"], 500)]
    page2 = [
        row(["S. No.", "District", "CHC", "SS", "vacancy per cent"], 60),
        row(["20", "Bemetara", "Saja", "2", "50"], 100),
    ]
    records, _, _ = R.select(SPEC, [(1, page1), (2, page2)])
    assert [r.district for r in records] == ["Bastar", "Bemetara"]


def test_a_table_without_serial_numbers_takes_rows_whose_values_parse():
    spec = R.Spec(
        id="X-2",
        report="X",
        label="Appendix 2",
        pages=(1, 1),
        level="FACILITY",
        entity_type="DISTRICT_HOSPITAL",
        ncols=3,
        name=0,
        cols={1: "opd.ent:yn", 2: "opd.dental:yn"},
    )
    pages = [
        (
            1,
            [
                row(["Name of DH", "ENT", "Dental"], 80),
                row(["Balod", "Yes", "No"], 100),
            ],
        )
    ]
    records, _, _ = R.select(spec, pages)
    assert [r.name for r in records] == ["Balod"]


def test_an_unreadable_value_in_a_data_row_is_a_problem_not_a_dropped_row():
    pages = [(1, [row(["1", "Balod", "Dondi", "five", "60"], 100)])]
    records, _, problems = R.select(SPEC, pages)
    assert len(records) == 1
    assert problems == [("X-1", 1, "1", "mo.sanctioned", "five")]


# ------------------------------------------------------------------- long


def test_long_rows_carry_the_value_and_the_text_as_printed():
    pages = [(7, [row(["1", "Balod", "Dondi", "5", "- 117"], 100)])]
    records, _, _ = R.select(SPEC, pages)
    long = R.to_long(SPEC, records)
    assert long == [
        {
            "table_id": "X-1",
            "pdf_page": 7,
            "serial": "1",
            "district_printed": "Balod",
            "block_printed": "",
            "name_printed": "Dondi",
            "period": "",
            "indicator": "mo.sanctioned",
            "value": 5,
            "value_text": "5",
        },
        {
            "table_id": "X-1",
            "pdf_page": 7,
            "serial": "1",
            "district_printed": "Balod",
            "block_printed": "",
            "name_printed": "Dondi",
            "period": "",
            "indicator": "mo.vacancy_pct",
            "value": -117,
            "value_text": "- 117",
        },
    ]


# ----------------------------------------------------------------- totals


def test_counts_are_checked_against_the_printed_total():
    pages = [
        (
            1,
            [
                row(["1", "Balod", "Dondi", "5", "60"], 100),
                row(["2", "Balod", "Gurur", "6", "50"], 115),
                row(["", "", "Total", "12", "55"], 130),
            ],
        )
    ]
    records, totals, _ = R.select(SPEC, pages)
    checks = R.check_totals(SPEC, records, totals)
    # a percentage is not a sum, so only the count column is compared
    assert checks == [
        {
            "table_id": "X-1",
            "indicator": "mo.sanctioned",
            "sum_of_rows": 11,
            "printed_total": 12,
            "agrees": False,
        }
    ]


# ------------------------------------------------- shapes met in later tables


def test_the_row_that_numbers_the_columns_is_not_data():
    spec = R.Spec(
        id="X-3",
        report="X",
        label="Appendix 3",
        pages=(1, 1),
        level="DISTRICT",
        entity_type="DISTRICT",
        ncols=4,
        key=0,
        name=1,
        cols={2: "beds.required", 3: "beds.available"},
    )
    pages = [
        (
            1,
            [
                row(["S. N.", "District Name", "Requirement", "Available beds"], 60),
                row(["1", "2", "3", "4 (3-2)"], 80),
                row(["1", "Raipur", "4,322", "6,948"], 100),
            ],
        )
    ]
    records, _, problems = R.select(spec, pages)
    assert [r.name for r in records] == ["Raipur"]
    assert problems == []


def test_a_cadre_column_becomes_part_of_the_indicator():
    """Medical-college tables list one row per college and cadre."""
    spec = R.Spec(
        id="X-4",
        report="X",
        label="Table 4",
        pages=(1, 1),
        level="FACILITY",
        entity_type="MEDICAL_COLLEGE",
        ncols=3,
        name=0,
        stack=1,
        cols={2: "sanctioned"},
    )
    pages = [
        (
            1,
            [
                row(["GMC/GMCH", "Cadre/Post", "Sanctioned strength"], 80),
                row(["Bilaspur", "Staff Nurse", "345"], 100),
                row(["Bilaspur", "Paramedical staff", "97"], 115),
            ],
        )
    ]
    records, _, _ = R.select(spec, pages)
    long = R.to_long(spec, records)
    assert [(x["name_printed"], x["indicator"], x["value"]) for x in long] == [
        ("Bilaspur", "staff_nurse.sanctioned", 345),
        ("Bilaspur", "paramedical_staff.sanctioned", 97),
    ]


def test_slug():
    assert R.slug("Obstetrics & Gynaecology") == "obstetrics_gynaecology"
    assert R.slug("  Staff  Nurse ") == "staff_nurse"


def test_a_year_column_becomes_the_period_of_each_value():
    """Surgery tables give one row per hospital and year; the hospital cell is
    merged down its years."""
    spec = R.Spec(
        id="X-5",
        report="X",
        label="Appendix 5",
        pages=(1, 1),
        level="FACILITY",
        entity_type="DISTRICT_HOSPITAL",
        ncols=3,
        name=0,
        period_col=1,
        carry=(0,),
        cols={2: "surgeries.general_surgery"},
    )
    pages = [
        (
            1,
            [
                row(["DHHs", "Year", "General Surgery"], 80),
                row(["Bhadrak", "2016-17", "873"], 100),
                row(["Bhadrak", "2017-18", "901"], 115),
            ],
        )
    ]
    records, _, _ = R.select(spec, pages)
    long = R.to_long(spec, records)
    assert [(x["name_printed"], x["period"], x["value"]) for x in long] == [
        ("Bhadrak", "2016-17", 873),
        ("Bhadrak", "2017-18", 901),
    ]


def test_values_without_a_year_column_take_the_table_period():
    spec = R.Spec(
        id="X-6",
        report="X",
        label="Appendix 6",
        pages=(1, 1),
        level="DISTRICT",
        entity_type="DISTRICT",
        ncols=2,
        name=0,
        as_of="March 2022",
        cols={1: "beds.available"},
    )
    records, _, _ = R.select(spec, [(1, [row(["Angul", "444"], 100)])])
    assert R.to_long(spec, records)[0]["period"] == "March 2022"


def test_a_table_with_hospitals_across_the_top_gives_one_record_per_hospital():
    """'OPD cases per doctor': a row per year, a pair of columns per hospital."""
    spec = R.Spec(
        id="X-7",
        report="X",
        label="Appendix 7",
        pages=(1, 1),
        level="FACILITY",
        entity_type="DISTRICT_HOSPITAL",
        ncols=5,
        period_col=0,
        wide_fixed=1,
        wide=(("Bhadrak", "Bhadrak", 1), ("Puri", "Puri", 3)),
        cols={1: "opd.patients", 2: "opd.cases_per_doctor"},
    )
    pages = [
        (
            1,
            [
                row(
                    [
                        "Year",
                        "OPD patients",
                        "per doctor",
                        "OPD patients",
                        "per doctor",
                    ],
                    80,
                ),
                row(["2016-17", "314939", "24226", "251715", "17980"], 100),
            ],
        )
    ]
    records, _, problems = R.select(spec, pages)
    long = R.to_long(spec, records)
    assert [
        (
            x["name_printed"],
            x["district_printed"],
            x["period"],
            x["indicator"],
            x["value"],
        )
        for x in long
    ] == [
        ("Bhadrak", "Bhadrak", "2016-17", "opd.patients", 314939),
        ("Bhadrak", "Bhadrak", "2016-17", "opd.cases_per_doctor", 24226),
        ("Puri", "Puri", "2016-17", "opd.patients", 251715),
        ("Puri", "Puri", "2016-17", "opd.cases_per_doctor", 17980),
    ]
    assert problems == []


def test_a_district_can_be_supplied_for_facilities_the_table_only_names():
    spec = R.Spec(
        id="X-8",
        report="X",
        label="Appendix 8",
        pages=(1, 1),
        level="FACILITY",
        entity_type="CHC",
        ncols=2,
        name=0,
        cols={1: "ipd.dental:yn"},
        district_of={"Tikabali": "Kandhamal"},
    )
    records, _, _ = R.select(
        spec, [(1, [row(["Tikabali", "No"], 100), row(["Raikia", "Yes"], 115)])]
    )
    assert [(r.name, r.district) for r in records] == [
        ("Tikabali", "Kandhamal"),
        ("Raikia", ""),
    ]


def test_a_column_can_carry_its_own_year():
    """'OPD patients by department': one column per year."""
    spec = R.Spec(
        id="X-9",
        report="X",
        label="Appendix 9",
        pages=(1, 1),
        level="FACILITY",
        entity_type="DISTRICT_HOSPITAL",
        ncols=4,
        name=0,
        stack=1,
        carry=(0,),
        cols={2: "opd_patients@2016-17", 3: "opd_patients@2017-18"},
    )
    pages = [
        (
            1,
            [
                row(["DHHs", "Department", "2016-17", "2017-18"], 80),
                row(["Kandhamal", "ENT", "NA", "2440"], 100),
            ],
        )
    ]
    records, _, problems = R.select(spec, pages)
    long = R.to_long(spec, records)
    assert [
        (x["indicator"], x["period"], x["value"], x["value_text"]) for x in long
    ] == [
        ("ent.opd_patients", "2016-17", None, "NA"),
        ("ent.opd_patients", "2017-18", 2440, "2440"),
    ]
    assert problems == []


# ------------------------------------------------ Assam and Tamil Nadu shapes


def test_a_hash_mark_is_a_footnote_not_a_number():
    assert R.parse_value("#", "int") == (None, True)


def test_a_number_with_its_percentage_in_brackets_gives_two_values():
    """Assam prints 'required staff (shortage per cent)' in one cell: '68 (65)'."""
    spec = R.Spec(
        id="X-10",
        report="X",
        label="Appendix II",
        pages=(1, 1),
        level="FACILITY",
        entity_type="DISTRICT_HOSPITAL",
        ncols=3,
        key=0,
        name=1,
        cols={2: "doctor.required|doctor.shortage_pct:np"},
    )
    pages = [
        (
            1,
            [
                row(["1", "Cachar", "68 (65)"], 100),
                row(["2", "Dima Hasao", "45(--)"], 115),
            ],
        )
    ]
    records, _, problems = R.select(spec, pages)
    long = R.to_long(spec, records)
    assert [
        (x["name_printed"], x["indicator"], x["value"], x["value_text"]) for x in long
    ] == [
        ("Cachar", "doctor.required", 68, "68 (65)"),
        ("Cachar", "doctor.shortage_pct", 65, "68 (65)"),
        ("Dima Hasao", "doctor.required", 45, "45(--)"),
        ("Dima Hasao", "doctor.shortage_pct", None, "45(--)"),
    ]
    assert problems == []


def test_a_row_naming_the_hospital_applies_to_the_rows_under_it():
    """Tamil Nadu's surgery table: a two-cell row '1 | DHQH, Cheyyar', then a row per year."""
    spec = R.Spec(
        id="X-11",
        report="X",
        label="Appendix 11",
        pages=(1, 1),
        level="FACILITY",
        entity_type="SAMPLED",
        ncols=3,
        period_col=1,
        section=(2, 1),
        cols={2: "surgeons.ent"},
    )
    pages = [
        (
            1,
            [
                row(["Sl No.", "Sampled HCF", "ENT"], 60),
                row(["1", "DHQH, Cheyyar"], 80),
                row(["1", "2016-17", "2"], 100),
                row(["1", "2017-18", "3"], 115),
                row(["2", "DHQH, Erode"], 130),
                row(["2", "2016-17", "1"], 145),
            ],
        )
    ]
    records, _, _ = R.select(spec, pages)
    assert [(r.name, r.period) for r in records] == [
        ("DHQH, Cheyyar", "2016-17"),
        ("DHQH, Cheyyar", "2017-18"),
        ("DHQH, Erode", "2016-17"),
    ]


def test_two_label_columns_can_name_the_indicator():
    """Tamil Nadu's specialist table: a row per department and SS/PIP, a column per hospital."""
    spec = R.Spec(
        id="X-12",
        report="X",
        label="Appendix 12",
        pages=(1, 1),
        level="FACILITY",
        entity_type="DISTRICT_HOSPITAL",
        ncols=4,
        stack=(0, 1),
        wide_fixed=2,
        stack_map={"ss": "sanctioned", "pip": "in_position"},
        prefix="specialist_",
        wide=(("Coimbatore", "Coimbatore", 2), ("Erode", "Erode", 3)),
        cols={2: ""},
    )
    pages = [
        (
            1,
            [
                row(["Department", "SS / PIP", "Coimbatore", "Erode"], 80),
                row(["Dental", "SS", "1", "3"], 100),
                row(["Dental", "PIP", "1", "2"], 115),
            ],
        )
    ]
    records, _, _ = R.select(spec, pages)
    long = R.to_long(spec, records)
    assert [(x["name_printed"], x["indicator"], x["value"]) for x in long] == [
        ("Coimbatore", "specialist_dental.sanctioned", 1),
        ("Erode", "specialist_dental.sanctioned", 3),
        ("Coimbatore", "specialist_dental.in_position", 1),
        ("Erode", "specialist_dental.in_position", 2),
    ]
