"""Where each CAG table is and what its columns mean.

Page numbers are PDF pages, counted from 1 the way a PDF viewer counts them.
`printed_offset` turns one into the page number printed on the sheet.

Only tables whose rows are facilities or districts are curated here. Everything
else in the appendices is still captured cell for cell by `extract.py --raw`.
"""
from cag.reshape import Spec

REPORTS = {
    "AS": dict(
        report_id="CAG-AS-2021-03", state="ASSAM", file="CAG_report_Assam.pdf",
        title="Performance Audit of Select District Hospitals for the year ended 31 March 2019",
        report_no="Report No. 3 of 2021", government="Government of Assam",
        audit_period="2014-15 to 2018-19", printed_offset=38,
        sha256_prefix="ffd87863dc244b59"),
    "CG": dict(
        report_id="CAG-CG-2024-02", state="CHHATTISGARH", file="PHIMS_report_Chattisgarh_24.pdf",
        title="Performance Audit of Public Health Infrastructure and Management of Health Services "
              "for the year ended March 2022",
        report_no="Report No. 02 of the year 2024", government="Government of Chhattisgarh",
        audit_period="2016-17 to 2021-22", printed_offset=37,
        sha256_prefix="483013129d6ec8cb"),
    "OD": dict(
        report_id="CAG-OD-2024-07", state="ODISHA", file="PHIMS_report_Odisha_24.pdf",
        title="Public Health Infrastructure and Management of Health Services in the State",
        report_no="Report No. 7 of the year 2024", government="Government of Odisha",
        audit_period="2016-17 to 2021-22", printed_offset=40,
        sha256_prefix="e8c8512a67f0e052"),
    "TN": dict(
        report_id="CAG-TN-2024-05", state="TAMIL NADU", file="PHIMS_report_TamilNadu_24.pdf",
        title="Performance Audit on Public Health Infrastructure and Management of Health Services",
        report_no="Report No. 5 of the year 2024", government="Government of Tamil Nadu",
        audit_period="2016-17 to 2021-22", printed_offset=37,
        sha256_prefix="f2c4165a08b817d1"),
}

# First PDF page of every appendix. An appendix runs to the page before the next.
APPENDIX_PAGES = {
    "AS": {"I": 103, "II": 104, "III": 106, "IV": 107, "V": 108, "_end": 114},
    "CG": {"2.1": 362, "2.2": 364, "2.3": 372, "3.1": 400, "3.2": 401, "3.3": 402, "4.1": 403,
           "4.2": 407, "4.3": 412, "4.4": 413, "4.5": 414, "4.6": 416, "4.7": 418, "4.8": 419,
           "4.9": 421, "4.10": 427, "4.11": 428, "4.12": 433, "4.13": 434, "4.14": 436,
           "5.1": 439, "5.2": 440, "5.3": 441, "5.4": 442, "5.5": 443, "5.6": 447, "6.1": 449,
           "6.2": 450, "_end": 451},
    "OD": {"1.1": 229, "1.2": 230, "1.3": 231, "2.1": 232, "2.2": 234, "2.3": 235, "2.4": 237,
           "2.5": 238, "2.6": 239, "2.7": 242, "2.8": 243, "2.9": 245, "2.10": 247, "2.11": 249,
           "2.12": 250, "3.1": 251, "3.2": 252, "3.3": 253, "3.4": 254, "3.5": 257, "3.6": 258,
           "3.7": 259, "3.8": 260, "3.9": 262, "3.10": 263, "3.11": 264, "3.12": 266, "4.1": 267,
           "4.2": 268, "4.3": 276, "4.4": 277, "5.1": 281, "6.1": 282, "6.2": 284, "7.1": 285,
           "8.1": 287, "_end": 289},
    "TN": {"1.1": 158, "2.1": 159, "2.2": 162, "2.3": 163, "2.4": 164, "2.5": 165, "2.6": 166,
           "2.7": 167, "3.1": 168, "3.2": 170, "3.3": 171, "3.4": 172, "3.5": 173, "3.6": 174,
           "3.7": 175, "3.8": 177, "3.9": 179, "3.10": 180, "3.11": 181, "3.12": 182, "3.13": 183,
           "3.14": 187, "3.15": 188, "3.16": 190, "3.17": 192, "3.18": 193, "3.19": 194,
           "3.20": 195, "3.21": 196, "4.1": 197, "4.2": 198, "4.3": 200, "4.4": 201, "4.5": 203,
           "4.6": 204, "4.7": 205, "4.8": 206, "5.1": 207, "5.2": 208, "5.3": 209, "5.4": 210,
           "5.5": 212, "6.1": 213, "7.1": 214, "7.2": 215, "7.3": 216, "7.4": 217, "8.1": 220,
           "8.2": 221, "8.3": 224, "8.4": 225, "8.5": 226, "9.1": 227, "9.2": 228, "9.3": 230,
           "_end": 232},
}

# ------------------------------------------------------------- indicators

MEASURES = {
    "sanctioned": "sanctioned strength (posts)",
    "in_position_regular": "persons in position, regular",
    "in_position_contractual": "persons in position, contractual",
    "in_position": "persons in position",
    "vacancy": "vacant posts (sanctioned minus in position; negative means excess)",
    "vacancy_pct": "vacancy as a percentage of sanctioned strength (negative means excess)",
    "shortage": "shortage (required or sanctioned minus available; negative means excess)",
    "shortage_pct": "shortage as a percentage of the requirement (negative means excess)",
    "excess_shortage": "excess (+) or shortage (-) against sanctioned strength",
    "required": "number required under the norm the table states",
    "available": "number available",
}
SUBJECTS = {
    "specialist": "Specialist doctors",
    "medical_officer": "Medical officers",
    "staff_nurse": "Staff nurses",
    "paramedic": "Paramedical staff",
    "doctor": "Doctors",
    "nurse": "Nurses",
    "beds": "Beds",
    "icu_beds": "ICU beds",
    "bls_ambulance": "Basic Life Support ambulances",
    "als_ambulance": "Advanced Life Support ambulances",
    "opd": "OPD service available (1 yes, 0 no)",
    "ipd": "IPD service available (1 yes, 0 no)",
}

STAFF6 = ("sanctioned", "in_position_regular", "in_position_contractual", "in_position",
          "vacancy", "vacancy_pct")
STAFF4 = ("sanctioned", "in_position", "vacancy", "vacancy_pct")


def block(subject, start, measures):
    """Consecutive columns for one subject: {start: 'subject.measure', ...}."""
    return {start + i: f"{subject}.{m}" for i, m in enumerate(measures)}


def join(*parts):
    out = {}
    for p in parts:
        out.update(p)
    return out


def yn(subject, start, names):
    return {start + i: f"{subject}.{n}:yn" for i, n in enumerate(names)}


# ------------------------------------------------------------ Chhattisgarh

CG = [
    Spec(id="CG-A2.1", report="CG", label="Appendix 2.1", pages=(362, 363), para="2.5.1",
         title="Sanctioned strength and men in position of specialists, medical officers, "
               "staff nurses and paramedical staff in all DHs in the State",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL", as_of="March 2022",
         ncols=26, key=0, name=1, district=1, name_fmt="District Hospital {name}",
         cols=join(block("specialist", 2, STAFF6), block("medical_officer", 8, STAFF6),
                   block("staff_nurse", 14, STAFF6), block("paramedic", 20, STAFF6)),
         total="total", expect=23),
    Spec(id="CG-A2.2", report="CG", label="Appendix 2.2", pages=(364, 371), para="2.5.2",
         title="Sanctioned strength and men in position of specialists, medical officers, "
               "staff nurses and paramedical staff in all CHCs in the State",
         level="FACILITY", entity_type="CHC", as_of="March 2022",
         ncols=27, key=0, district=1, name=2, carry=(1,), name_fmt="CHC {name}",
         cols=join(block("specialist", 3, STAFF6), block("medical_officer", 9, STAFF6),
                   block("staff_nurse", 15, STAFF6), block("paramedic", 21, STAFF6)),
         total="total", expect=172),
    Spec(id="CG-A2.3", report="CG", label="Appendix 2.3", pages=(372, 399), para="2.5.3",
         title="Sanctioned strength, men in position and vacant posts in all PHCs in the State",
         level="FACILITY", entity_type="PHC", as_of="March 2022",
         ncols=16, key=0, district=1, block=2, name=3, carry=(1, 2), name_fmt="PHC {name}",
         cols=join(block("medical_officer", 4, STAFF4), block("staff_nurse", 8, STAFF4),
                   block("paramedic", 12, STAFF4)),
         total="total", expect=776),
    Spec(id="CG-T2.11", report="CG", label="Table 2.11", pages=(68, 68), para="2.6",
         title="Category-wise sanctioned strength, persons in position and vacancies in "
               "Government Medical College Hospitals",
         level="FACILITY", entity_type="MEDICAL_COLLEGE", as_of="March 2022",
         ncols=10, name=0, stack=1, name_fmt="Government Medical College Hospital {name}",
         cols={2: "sanctioned", 3: "in_position_regular", 4: "in_position_contractual",
               5: "in_position", 6: "vacancy_against_regular", 7: "vacancy",
               8: "vacancy_against_regular_pct", 9: "vacancy_pct"}),
    Spec(id="CG-A3.1", report="CG", label="Appendix 3.1", pages=(400, 400), para="3.3.1.1",
         title="Availability of OPD services in DHs in the State",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL",
         ncols=11, name=0, district=0, name_fmt="District Hospital {name}",
         cols=yn("opd", 1, ("ent", "general_medicine", "paediatrics", "general_surgery",
                            "ophthalmology", "dental", "obstetrics_gynaecology", "psychiatry",
                            "orthopaedics", "dermatology_venereology")),
         expect=23),
    Spec(id="CG-A3.2", report="CG", label="Appendix 3.2", pages=(401, 401), para="3.8.4(i)",
         title="District-wise population and requirement of ambulances",
         level="DISTRICT", entity_type="DISTRICT",
         ncols=9, key=0, name=1, district=1,
         cols={2: "population", 3: "bls_ambulance.required", 4: "bls_ambulance.available",
               5: "bls_ambulance.shortage", 6: "als_ambulance.required",
               7: "als_ambulance.available", 8: "als_ambulance.shortage"},
         total="total", expect=28),
    Spec(id="CG-A5.1", report="CG", label="Appendix 5.1", pages=(439, 439), para="5.7",
         title="District-wise population and availability of beds",
         level="DISTRICT", entity_type="DISTRICT",
         ncols=7, key=0, name=1, district=1,
         cols={2: "population", 3: "beds.required", 4: "beds.available", 5: "beds.shortage",
               6: "beds.shortage_pct"},
         total="total", expect=28),
    Spec(id="CG-A5.2", report="CG", label="Appendix 5.2", pages=(440, 440), para="5.7(i)",
         title="Bed capacity and ICU beds against the beds required for the district's "
               "population, district hospitals of the State",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL",
         ncols=9, key=0, name=1, district=1, name_fmt="District Hospital {name}",
         cols={2: "population", 3: "beds.required", 4: "beds.functional", 5: "beds.shortage",
               6: "icu_beds.required", 7: "icu_beds.available", 8: "icu_beds.shortage"},
         total="total", expect=23),
    Spec(id="CG-A5.3", report="CG", label="Appendix 5.3", pages=(441, 441), para="5.7(i)",
         title="Functional beds against sanctioned beds in District Hospitals in the State",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL",
         ncols=4, name=0, district=0, name_fmt="District Hospital {name}",
         cols={1: "beds.sanctioned", 2: "beds.functional", 3: "beds.excess_shortage"},
         total="total", expect=23),
]

# ------------------------------------------------------------------ Odisha

SS_PIP = ("sanctioned", "in_position")
SS_PIP_EX = ("sanctioned", "in_position", "excess_shortage")
SS_PIP_SH = ("sanctioned", "in_position", "shortage", "shortage_pct")
YEARS = ("2016-17", "2017-18", "2018-19", "2019-20", "2020-21", "2021-22")

OD_DEPARTMENTS = ("medicine", "surgery", "obstetrics_gynaecology", "paediatrics", "anaesthesia",
                  "ophthalmology", "orthopaedics", "radiology", "pathology", "ent", "tb_cd",
                  "dermatology", "psychiatry", "others")

OD = [
    Spec(id="OD-A1.1", report="OD", label="Appendix 1.1", pages=(229, 229), para="1.1",
         title="Medical Colleges and Hospitals in the State at the end of 2022-23",
         level="FACILITY", entity_type="MEDICAL_COLLEGE", as_of="2022-23",
         ncols=4, key=0, name=1, cols={2: "year_established", 3: "institute_type:text"}, expect=16),
    Spec(id="OD-A2.1", report="OD", label="Appendix 2.1", pages=(232, 233), para="2.1",
         title="District-wise sanctioned strength and persons-in-position of doctors, nurses "
               "and paramedics",
         level="DISTRICT", entity_type="DISTRICT", as_of="March 2022",
         ncols=18, key=0, name=1, district=1,
         cols=join(block("specialist", 2, SS_PIP_SH), block("doctor", 6, SS_PIP_SH),
                   block("staff_nurse", 10, SS_PIP_SH), block("paramedic", 14, SS_PIP_SH)),
         total="total", expect=32,
         note="Rows 31 and 32 are 'State Headquarters' and 'Other sectors', not districts."),
    Spec(id="OD-A2.2", report="OD", label="Appendix 2.2", pages=(234, 234), para="2.1.1, 2.1.3, 2.1.4.1",
         title="Manpower availability in the DHHs of the State, as on 31 March 2022",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL", as_of="31 March 2022",
         ncols=14, key=0, name=1, district=1, name_fmt="District Headquarter Hospital {name}",
         cols=join(block("specialist", 2, SS_PIP_EX), block("doctor", 5, SS_PIP_EX),
                   block("nurse", 8, SS_PIP_EX), block("paramedic", 11, SS_PIP_EX)),
         total="total", expect=32),
    Spec(id="OD-A2.3", report="OD", label="Appendix 2.3", pages=(235, 236), para="2.1.2",
         title="Department-wise availability of specialists in the DHHs of the State, "
               "as on 31 March 2022",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL", as_of="31 March 2022",
         ncols=30, key=0, name=1, district=1, name_fmt="District Headquarter Hospital {name}",
         cols=join(*[block(f"specialist_{d}", 2 + 2 * i, SS_PIP) for i, d in enumerate(OD_DEPARTMENTS)]),
         total="total", expect=32),
    Spec(id="OD-A2.4", report="OD", label="Appendix 2.4", pages=(237, 237), para="2.1.3",
         title="Availability of manpower in the CHCs of the State, as on 31 March 2022",
         level="DISTRICT", entity_type="DISTRICT", as_of="31 March 2022",
         ncols=25, key=0, name=1, district=1,
         cols=join({2: "chc.count"},
                   *[block(f"chc_{d}", 3 + 2 * i, SS_PIP) for i, d in enumerate(
                       ("specialist_medicine", "specialist_surgery", "specialist_paediatrics",
                        "specialist_obstetrics_gynaecology", "gdmo", "doctor", "dental",
                        "ayush_doctor", "emergency_doctor", "nurse", "paramedic"))]),
         total="total", expect=30),
    Spec(id="OD-A2.5", report="OD", label="Appendix 2.5", pages=(238, 238), para="2.1.3, 7.2.1",
         title="Availability of manpower in the PHCs of the State, as on 31 March 2022",
         level="DISTRICT", entity_type="DISTRICT", as_of="31 March 2022",
         ncols=11, key=0, name=1, district=1,
         cols={2: "phc.count", 3: "phc_doctor.sanctioned", 4: "phc_nurse.sanctioned",
               5: "phc_paramedic.sanctioned", 6: "phc_other.sanctioned",
               7: "phc_doctor.in_position", 8: "phc_nurse.in_position",
               9: "phc_paramedic.in_position", 10: "phc_other.in_position"},
         total="total", expect=30),
    Spec(id="OD-A2.7", report="OD", label="Appendix 2.7", pages=(242, 242), para="2.1.5",
         title="Availability of manpower in the SCs of the State, as on 31 March 2022",
         level="DISTRICT", entity_type="DISTRICT", as_of="31 March 2022",
         ncols=7, key=0, name=1, district=1,
         cols={2: "sc.sanctioned_count", 3: "sc_anm.sanctioned", 4: "sc_health_worker_male.sanctioned",
               5: "sc_anm.in_position", 6: "sc_health_worker_male.in_position"},
         total="total", expect=30),
    Spec(id="OD-A2.8", report="OD", label="Appendix 2.8", pages=(243, 244), para="2.1.8",
         title="Availability of human resources under AYUSH (Ayurvedic)",
         level="DISTRICT", entity_type="DISTRICT",
         ncols=11, key=0, name=1, district=1,
         cols=join({2: "ayurvedic_dispensary.count"}, block("ayurvedic_medical_officer", 3, SS_PIP_SH),
                   block("ayurvedic_assistant", 7, SS_PIP_SH)),
         total="total", expect=30),
    Spec(id="OD-A2.9", report="OD", label="Appendix 2.9", pages=(245, 246), para="2.1.8",
         title="Availability of human resources under AYUSH (Homoeopathy)",
         level="DISTRICT", entity_type="DISTRICT",
         ncols=11, key=0, name=1, district=1,
         cols=join({2: "homoeopathic_dispensary.count"}, block("homoeopathic_medical_officer", 3, SS_PIP_SH),
                   block("homoeopathic_assistant", 7, SS_PIP_SH)),
         total="total", expect=30),
    Spec(id="OD-A2.10", report="OD", label="Appendix 2.10", pages=(247, 248), para="2.1.8",
         title="Availability of human resources under AYUSH (Unani)",
         level="DISTRICT", entity_type="DISTRICT",
         ncols=11, key=0, name=1, district=1,
         cols=join({2: "unani_dispensary.count"}, block("unani_medical_officer", 3, SS_PIP_SH),
                   block("unani_assistant", 7, SS_PIP_SH)),
         total="total"),
    Spec(id="OD-A2.11", report="OD", label="Appendix 2.11", pages=(249, 249), para="2.2",
         title="Manpower availability (teaching) in the Medical College and Hospitals of the "
               "State as on 31 March 2022",
         level="FACILITY", entity_type="MEDICAL_COLLEGE", as_of="31 March 2022",
         ncols=20, key=0, name=1,
         cols=join(*[block(c, 2 + 3 * i, SS_PIP_EX) for i, c in enumerate(
             ("professor", "associate_professor", "assistant_professor", "senior_resident",
              "junior_resident", "tutor"))]),
         total="total", expect=8),
    Spec(id="OD-A2.12", report="OD", label="Appendix 2.12", pages=(250, 250), para="2.2",
         title="Availability of manpower (non-teaching clinical) in the Medical College and "
               "Hospitals of the State, as on 31 March 2022",
         level="FACILITY", entity_type="MEDICAL_COLLEGE", as_of="31 March 2022",
         ncols=8, key=0, name=1,
         cols=join(block("nursing_officer", 2, SS_PIP_EX), block("paramedic", 5, SS_PIP_EX)),
         total="total", expect=8),
    Spec(id="OD-A3.1", report="OD", label="Appendix 3.1", pages=(251, 251), para="3.1",
         title="District-wise shortage of CHCs, PHCs and SCs",
         level="DISTRICT", entity_type="DISTRICT",
         ncols=12, key=0, name=1, district=1,
         cols=join({2: "population"},
                   *[block(t, 3 + 3 * i, ("required", "functional", "shortage"))
                     for i, t in enumerate(("chc", "phc", "sc"))]),
         total="^state$", expect=30),
    Spec(id="OD-A3.3", report="OD", label="Appendix 3.3", pages=(253, 253), para="3.2.1.1",
         title="Availability of OPD services at DHHs of the State, as on 31 March 2022",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL", as_of="31 March 2022",
         ncols=12, key=0, name=1, district=1, name_fmt="District Headquarter Hospital {name}",
         cols=yn("opd", 2, ("general_medicine", "general_surgery", "obstetrics_gynaecology",
                            "paediatrics", "ophthalmology", "ent", "dermatology_venereology",
                            "psychiatry", "orthopaedics", "dental")),
         expect=32),
    Spec(id="OD-A3.4", report="OD", label="Appendix 3.4", pages=(254, 256), para="3.2.2",
         title="Department-wise OPD patients in the test-checked DHHs",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL",
         ncols=8, name=0, district=0, stack=1, carry=(0,),
         name_fmt="District Headquarter Hospital {name}",
         cols={2 + i: f"opd_patients@{y}" for i, y in enumerate(YEARS)}),
    Spec(id="OD-A3.5", report="OD", label="Appendix 3.5", pages=(257, 257), para="3.2.2.1",
         title="OPD cases per doctor per annum in the test-checked DHHs",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL",
         ncols=15, period_col=0, wide_fixed=1, name_fmt="District Headquarter Hospital {name}",
         wide=tuple((d, d, 1 + 2 * i) for i, d in enumerate(
             ("Bhadrak", "Dhenkanal", "Kandhamal", "Nabarangpur", "Nuapada", "Puri", "Sundargarh"))),
         cols={1: "opd.patients", 2: "opd.cases_per_doctor"}),
    Spec(id="OD-A3.6", report="OD", label="Appendix 3.6", pages=(258, 258), para="3.3.1.1",
         title="Availability of IPD services in the DHHs, as on 31 March 2022",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL", as_of="31 March 2022",
         ncols=13, key=0, name=1, district=1, name_fmt="District Headquarter Hospital {name}",
         cols=yn("ipd", 2, ("ent", "general_medicine", "paediatrics", "general_surgery",
                            "ophthalmology", "dental", "obstetrics_gynaecology", "psychiatry",
                            "orthopaedics", "dermatology_venereology", "sncu")),
         expect=32),
    Spec(id="OD-A3.7", report="OD", label="Appendix 3.7", pages=(259, 259), para="3.3.1.2",
         title="Availability of IPD services in the test-checked CHCs, as on 31 March 2022",
         level="FACILITY", entity_type="SAMPLED", as_of="31 March 2022", sample_types=("CHC",),
         ncols=6, name=0,
         cols=yn("ipd", 1, ("general_medicine", "general_surgery", "obstetrics_gynaecology",
                            "paediatrics", "dental")),
         expect=14),
    Spec(id="OD-A3.8", report="OD", label="Appendix 3.8", pages=(260, 261), para="3.4",
         title="Availability of line services in the DHHs, as on 31 March 2022",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL", as_of="31 March 2022",
         ncols=12, key=0, name=1, district=1, name_fmt="District Headquarter Hospital {name}",
         cols=yn("service", 2, ("emergency", "accident_trauma_care", "imaging", "pathology",
                                "ambulance", "blood_bank", "biomedical_waste_management", "icu",
                                "oxygen_plant", "mortuary")),
         expect=32),
    Spec(id="OD-A3.10", report="OD", label="Appendix 3.10", pages=(263, 263), para="3.5",
         title="Availability of maternal and child care services and availability of beds in "
               "DHHs, as on 31 March 2022",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL", as_of="31 March 2022",
         ncols=5, key=0, name=1, district=1, name_fmt="District Headquarter Hospital {name}",
         cols={2: "service.maternal_child_care:yn", 3: "mch_beds.sanctioned", 4: "mch_beds.functional"},
         total="total", expect=32),
    Spec(id="OD-A3.11", report="OD", label="Appendix 3.11", pages=(264, 265), para="3.6.1.2",
         title="Surgeries per surgeon per annum in the test-checked DHHs, 2016-17 to 2021-22",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL",
         ncols=11, name=0, district=0, period_col=1, carry=(0,),
         name_fmt="District Headquarter Hospital {name}",
         cols=join(*[{2 + 3 * i + j: f"{m}.{d}" for j, d in enumerate(
             ("general_surgery", "orthopaedics", "ophthalmology"))}
             for i, m in enumerate(("surgeries", "surgeons", "surgeries_per_surgeon"))])),
    Spec(id="OD-A3.12", report="OD", label="Appendix 3.12", pages=(266, 266), para="3.9.3.1",
         title="Availability of 108-Ambulances in the State",
         level="DISTRICT", entity_type="DISTRICT",
         ncols=5, key=0, name=1, district=1,
         cols={2: "als_ambulance.available", 3: "bls_ambulance.available", 4: "ambulance_108.available"},
         total="total", expect=30),
    Spec(id="OD-A5.1", report="OD", label="Appendix 5.1", pages=(281, 281), para="5.1.7.1",
         title="Availability of beds in DHHs, as on 31 March 2022",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL", as_of="31 March 2022",
         ncols=4, key=0, name=1, district=1, name_fmt="District Headquarter Hospital {name}",
         cols={2: "beds.sanctioned", 3: "beds.functional"},
         total="total", expect=32),
    Spec(id="OD-A7.1", report="OD", label="Appendix 7.1", pages=(285, 286), para="7.2.1",
         title="Ayushman Bharat: operationalisation of Health and Wellness Centres",
         level="DISTRICT", entity_type="DISTRICT",
         ncols=11, key=0, name=1, district=1,
         cols={2: "sc.count", 3: "sc_to_hwc.target", 4: "sc_to_hwc.converted",
               5: "phc_other.count", 6: "phc_other_to_hwc.target", 7: "phc_other_to_hwc.converted",
               8: "uphc.count", 9: "uphc_to_hwc.target", 10: "uphc_to_hwc.converted"},
         total="total", expect=30),
]

# -------------------------------------------------------------- Tamil Nadu

TN_DHQH_DISTRICTS = ("Coimbatore", "Cuddalore", "Dharmapuri", "Erode", "Kancheepuram",
                     "Kanyakumari", "Madurai", "Perambalur", "Ranipet", "Salem", "Sivaganga",
                     "Tenkasi", "Thanjavur", "Theni", "Thoothukudi", "Tiruchirapalli",
                     "Tiruvannamalai", "Thiruvarur")
DR_NR_PM = ("doctor", "nurse", "paramedic", "staff_total")


def by_cadre(measure, start):
    """Four columns Dr | Nr | PM | Total for one measure."""
    return {start + i: f"{c}.{measure}" for i, c in enumerate(DR_NR_PM)}


TN_STAFF_NORMS = ("required", "sanctioned", "shortage_vs_norm_pct", "in_position", "vacancy_pct")

TN = [
    Spec(id="TN-A2.1", report="TN", label="Appendix 2.1", pages=(159, 161), para="2.2, 5.1.2",
         title="Details of vacancies in all Medical College Hospitals in the State as of March 2022",
         level="FACILITY", entity_type="MEDICAL_COLLEGE", as_of="March 2022",
         ncols=16, key=0, name=1,
         cols=join({2: "year_established", 3: "mbbs_seats"},
                   *[block(c, 4 + 3 * i, ("sanctioned", "in_position", "vacancy"))
                     for i, c in enumerate(("doctor", "nurse", "paramedic", "other_staff"))]),
         total="total", expect=36,
         note="Doctor counts exclude medical-college faculty, who may also do clinical work."),
    Spec(id="TN-A2.2", report="TN", label="Appendix 2.2", pages=(162, 162), para="2.2",
         title="Sanctioned strength and persons-in-position of specialist doctors in the "
               "District Headquarters hospitals as of March 2022",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL", as_of="March 2022",
         ncols=21, stack=(0, 1), wide_fixed=2, prefix="specialist_",
         stack_map={"ss": "sanctioned", "pip": "in_position"},
         name_fmt="District Headquarters Hospital {name}",
         wide=tuple((d, d, 2 + i) for i, d in enumerate(TN_DHQH_DISTRICTS)), cols={2: ""},
         note="18 DHQHs. The table has no anaesthesia row and no Nilgiris column."),
    Spec(id="TN-A2.3", report="TN", label="Appendix 2.3", pages=(163, 163), para="2.2",
         title="Sanctioned strength and persons-in-position in the sampled Block PHCs as of March 2022",
         level="FACILITY", entity_type="SAMPLED", as_of="March 2022", sample_types=("BPHC",),
         ncols=22, key=0, name=1,
         cols=join(*[by_cadre(m, 2 + 4 * i) for i, m in enumerate(TN_STAFF_NORMS)]),
         total="total", expect=10),
    Spec(id="TN-A2.4", report="TN", label="Appendix 2.4", pages=(164, 164), para="2.2",
         title="Sanctioned strength and persons-in-position in all the sampled PHCs as of March 2022",
         level="FACILITY", entity_type="SAMPLED", as_of="March 2022",
         sample_types=("PHC", "UPHC", "APHC", "Urban PHC"),
         ncols=22, key=0, name=1,
         cols=join(*[by_cadre(m, 2 + 4 * i) for i, m in enumerate(TN_STAFF_NORMS)]),
         expect=16),
    Spec(id="TN-A2.5", report="TN", label="Appendix 2.5", pages=(165, 165), para="2.3.1",
         title="Shortage of manpower against IPHS norms and vacancy percentage in sampled "
               "secondary care HCFs as of March 2022",
         level="FACILITY", entity_type="SAMPLED", as_of="March 2022",
         sample_types=("DHQH", "TKH", "NTKH"),
         ncols=23, key=0, name=1,
         cols=join({2: "beds.strength"},
                   *[by_cadre(m, 3 + 4 * i) for i, m in enumerate(TN_STAFF_NORMS)]),
         expect=16),
    Spec(id="TN-A2.6", report="TN", label="Appendix 2.6", pages=(166, 166), para="2.9",
         title="District-wise distribution of ambulances, EMTs and pilots",
         level="DISTRICT", entity_type="DISTRICT",
         ncols=5, key=0, name=1, district=1,
         cols={2: "ambulance_108.available", 3: "ambulance_emt.available",
               4: "ambulance_pilot.available"},
         total="total", expect=38),
    Spec(id="TN-A2.7", report="TN", label="Appendix 2.7", pages=(167, 167), para="2.10",
         title="District-wise details of ASHAs posted",
         level="DISTRICT", entity_type="DISTRICT",
         ncols=4, key=0, name=1, district=1,
         cols={2: "asha.sanctioned", 3: "asha.in_position"},
         total="total", expect=30),
    Spec(id="TN-A3.3", report="TN", label="Appendix 3.3", pages=(171, 171), para="3.1.3",
         title="Availability of specialist OPD services in all non-sampled DHQHs during 2021-22",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL", as_of="2021-22",
         ncols=14, key=0, name=1, district=1, name_fmt="District Headquarters Hospital {name}",
         cols=join(yn("opd", 2, ("ent", "general_medicine", "paediatrics", "general_surgery",
                                 "ophthalmology", "dental", "obstetrics_gynaecology", "psychiatry",
                                 "orthopaedics", "dermatology_venereology", "others")),
                   {13: "opd.others_specified:text"}),
         expect=13),
    Spec(id="TN-A3.13", report="TN", label="Appendix 3.13", pages=(183, 186), para="3.2.9",
         title="Average number of surgeries per surgeon in the sampled secondary care hospitals",
         level="FACILITY", entity_type="SAMPLED", sample_types=("DHQH", "TKH", "NTKH"),
         ncols=14, period_col=1, section=(2, 1),
         cols=join(*[{2 + 2 * i: f"surgeons.{d}", 3 + 2 * i: f"surgeries_per_surgeon.{d}"}
                     for i, d in enumerate(("ent", "general_surgery", "obstetrics_gynaecology",
                                            "ophthalmology", "orthopaedics", "dental"))])),
    Spec(id="TN-A3.19", report="TN", label="Appendix 3.19", pages=(194, 194), para="3.6",
         title="Availability of mandatory pathological services in all DHQHs",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL",
         ncols=7, key=0, name=1, district=1, name_fmt="District Headquarters Hospital {name}",
         cols={2: "pathology_tests.clinical_pathology_of_29", 3: "pathology_tests.pathology_of_8",
               4: "pathology_tests.microbiology_of_7", 5: "pathology_tests.serology_of_7",
               6: "pathology_tests.biochemistry_of_21"},
         expect=18),
    Spec(id="TN-A5.1", report="TN", label="Appendix 5.1", pages=(207, 207), para="5.1.1",
         title="District-wise requirement and availability of PHCs as per prescribed IPHS norms",
         level="DISTRICT", entity_type="DISTRICT",
         ncols=14, key=0, name=1, district=1,
         cols=join(*[{2 + 3 * i + j: f"{m}_{a}" if m == "population" else f"phc_{a}.{m}"
                      for j, a in enumerate(("rural", "urban", "total"))}
                     for i, m in enumerate(("population", "required", "available", "surplus_shortfall"))]),
         total="total", expect=32),
    Spec(id="TN-A5.5", report="TN", label="Appendix 5.5", pages=(212, 212), para="5.4.2",
         title="Availability of beds in all DHQHs during 2016-22",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL",
         ncols=8, key=0, name=1, district=1, name_fmt="District Headquarters Hospital {name}",
         cols={2 + i: f"beds.strength@{y}" for i, y in enumerate(YEARS)},
         expect=32,
         note="'#' marks a year after the DHQH was upgraded to a medical college hospital."),
]

# ------------------------------------------------------------------- Assam

AS = [
    Spec(id="AS-AI", report="AS", label="Appendix I", pages=(103, 103), para="1.4.6",
         title="Sample selection of District Hospitals on the basis of Z-score normalisation",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL", as_of="2018-19",
         ncols=12, key=0, district=1, name=2,
         cols={3: "mmr", 4: "mmr_z_score:num", 5: "imr", 6: "imr_z_score:num",
               7: "total_z_score:num", 8: "terrain:text", 9: "imr_mmr_category:text",
               10: "region:text", 11: "selected_for_audit:yn"},
         note="The Chirang hospital's name is unreadable in the PDF's own text layer "
              "('WhwlsoSwmblaBasumatary'); it is kept as printed and not used as a name."),
    Spec(id="AS-AII", report="AS", label="Appendix II", pages=(104, 104), para="3.1",
         title="Position of doctors, nurses and paramedics against required bed capacity based "
               "on population, district hospitals of the State",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL", as_of="2018-19",
         ncols=14, key=0, name=1, district=1, name_fmt="District Hospital {name}",
         cols={2: "mmr", 3: "district_distressed:yn", 4: "population_lakh:num",
               5: "beds.required", 6: "beds.available", 7: "beds.shortage_pct",
               8: "doctor.in_position", 9: "nurse.in_position", 10: "paramedic.in_position",
               11: "doctor.required|doctor.shortage_pct:np",
               12: "nurse.required|nurse.shortage_pct:np",
               13: "paramedic.required|paramedic.shortage_pct:np"},
         total="^total", expect=25),
    Spec(id="AS-AIII", report="AS", label="Appendix III", pages=(106, 106), para="3.3.1",
         title="Position of equipment in the clinical departments of JMCH",
         level="FACILITY", entity_type="DISTRICT_HOSPITAL",
         ncols=4, key=0, stack=1, name_fmt="Jorhat Medical College and Hospital",
         district_const="Jorhat",
         cols={2: "equipment.required", 3: "equipment.available"}, total="total"),
    Spec(id="AS-AIV", report="AS", label="Appendix IV", pages=(107, 107), para="6.8",
         title="Supply of zero-dose Hep-B, OPV and BCG vaccines to districts and percentage of "
               "newborns administered the vaccines",
         level="DISTRICT", entity_type="DISTRICT",
         ncols=14, name=0, district=0, period_col=1, carry=(0,), skip=("^total$",),
         cols=join({2: "live_births", 3: "vaccine_hep_b_and_opv.required_doses_each",
                    4: "vaccine_bcg.required_doses"},
                   {5 + i: f"vaccine_{v}.supplied_doses" for i, v in enumerate(("hep_b", "opv", "bcg"))},
                   {8 + i: f"vaccine_{v}.supply_shortage_pct" for i, v in enumerate(("hep_b", "opv", "bcg"))},
                   {11 + i: f"vaccine_{v}.administered|vaccine_{v}.administered_pct:np"
                    for i, v in enumerate(("hep_b", "opv", "bcg"))}),
         note="The header shows three 'required' columns but each row prints two figures: one "
              "under Hep-B and OPV together, one under BCG. Read here as one requirement shared by "
              "Hep-B and OPV, which is what the printed Hep-B shortage percentages imply. "
              "The table prints a total per year; the 2018-19 rows sum to it."),
]

CURATED = CG + OD + TN + AS

# ------------------------------------------------------------ audit sample

# The facilities each audit visited ("test-checked", "sampled"). Type is as the
# report prints it. Source is where the list is printed.
SAMPLE = {
    "TN": dict(source="Appendix 1.1 (PDF page 158)", units=[
        ("Erode", "GMCH, Erode", "GMCH"), ("Karur", "GMCH, Karur", "GMCH"),
        ("Thanjavur", "GMCH, Thanjavur", "GMCH"), ("Theni", "GMCH, Theni", "GMCH"),
        ("Tiruvannamalai", "GMCH, Tiruvannamalai", "GMCH"),
        ("Erode", "Erode", "DHQH"), ("Erode", "Bhavani", "TKH"), ("Erode", "Kavandapadi", "NTKH"),
        ("Karur", "Manmangalam", "TKH"), ("Karur", "Velayuthapalayam", "NTKH"),
        ("Perambalur", "Perambalur", "DHQH"), ("Perambalur", "Karai", "TKH"),
        ("Thanjavur", "Kumbakonam", "DHQH"), ("Thanjavur", "Orathanadu", "TKH"),
        ("Thanjavur", "Thirukkattupalli", "NTKH"),
        ("Theni", "Periyakulam", "DHQH"), ("Theni", "Andipatti", "TKH"), ("Theni", "Chinnamanur", "NTKH"),
        ("Tiruvannamalai", "Cheyyar", "DHQH"), ("Tiruvannamalai", "Thandarampattu", "TKH"),
        ("Tiruvannamalai", "Thanipadi", "NTKH"),
        ("Erode", "Chennimalai", "BPHC"), ("Erode", "Modakurchi", "BPHC"), ("Erode", "Sivagiri", "BPHC"),
        ("Erode", "Thingalur", "BPHC"), ("Erode", "Erode (Gandhiji Road)", "Urban PHC"),
        ("Erode", "Gobichettipalaiyam Town", "Urban PHC"),
        ("Karur", "Chinnadharapuram", "BPHC"), ("Karur", "Kadavur", "APHC"),
        ("Karur", "Karur Town (Azad Road)", "Urban PHC"),
        ("Perambalur", "Ammapalayam", "UPHC"), ("Perambalur", "Kaikalathur", "PHC"),
        ("Thanjavur", "Naducauvery", "BPHC"), ("Thanjavur", "Vallam", "BPHC"),
        ("Thanjavur", "Chakkarapalli", "PHC"), ("Thanjavur", "Poondi", "PHC"),
        ("Thanjavur", "Kumbakonam Town (EVRM)", "Urban PHC"),
        ("Thanjavur", "Thanjavur (Kallukulam)", "Urban PHC"),
        ("Theni", "Kadamalaigundu", "UPHC"), ("Theni", "Kurangani", "PHC"),
        ("Theni", "Theni Town (Bommayagoundanpatti)", "Urban PHC"),
        ("Tiruvannamalai", "Vettavalam", "BPHC"), ("Tiruvannamalai", "Jamunamarathur", "UPHC"),
        ("Tiruvannamalai", "Karapattu", "BPHC"), ("Tiruvannamalai", "Nammiyampattu", "BPHC"),
        ("Tiruvannamalai", "Santhavasal", "PHC"),
        ("Tiruvannamalai", "Tiruvannamalai Town (Central)", "Urban PHC"),
    ]),
    "OD": dict(source="Appendix 1.3 (PDF page 231)", units=[
        ("Ganjam", "MKCG Medical College and Hospital, Berhampur", "MCH"),
        ("Mayurbhanj", "PRM Medical College and Hospital, Baripada", "MCH"),
        ("Bhadrak", "Bhadrak", "DHH"), ("Puri", "Puri", "DHH"), ("Dhenkanal", "Dhenkanal", "DHH"),
        ("Sundargarh", "Sundargarh", "DHH"), ("Kandhamal", "Kandhamal", "DHH"),
        ("Nabarangpur", "Nabarangpur", "DHH"), ("Nuapada", "Nuapada", "DHH"),
        ("Bhadrak", "Basudevpur", "CHC"), ("Bhadrak", "Barapada", "CHC"),
        ("Puri", "Nimapara", "CHC"), ("Puri", "Bangurigaon", "CHC"),
        ("Dhenkanal", "Khajuriakata", "CHC"), ("Dhenkanal", "Sriramchandrapur", "CHC"),
        ("Sundargarh", "Lahunipara", "CHC"), ("Sundargarh", "Kuarmunda", "CHC"),
        ("Kandhamal", "Raikia", "CHC"), ("Kandhamal", "Tikabali", "CHC"),
        ("Nabarangpur", "Kosagumuda", "CHC"), ("Nabarangpur", "Papadahandi", "CHC"),
        ("Nuapada", "Khariar Road", "CHC"), ("Nuapada", "Komana", "CHC"),
    ]),
    "CG": dict(source="Paragraph 1.5, audit coverage (PDF page 38)", units=[
        (d, d, "DH") for d in ("Balod", "Bilaspur", "Kondagaon", "Korea", "Raipur", "Sukma", "Surajpur")
    ]),
    "AS": dict(source="Appendix I, 'Selected' column (PDF page 103), and paragraph 1.4.6", units=[
        ("Jorhat", "Jorhat", "DH"),
    ]),
}
