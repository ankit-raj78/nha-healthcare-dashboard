"""Audit rows -> entities: one per real district or facility, however the
tables spell it.

A district hospital is "Balod" in one appendix, "Baikunthpur" (its town) in
another and "Coimbatore (Pollachi)" in a third; a medical college is a full name
in the list of colleges and "MKCG MCH, Berhampur" in the staffing table. This
module gives each a stable `entity_id` so the values of every table land on the
same thing, and resolves its district to an LGD code.

    district rows      LGD-<code>
    district hospital  <report>-DH-<lgd code>         one per district
    CHC / PHC          <report>-CHC-<code>-<NAME>     named within a district
    medical college    <report>-MCH-<PLACE or NAME>
"""

import os
import re
import sys

from rapidfuzz import fuzz

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import lgd as L  # noqa: E402
from cag import specs  # noqa: E402
from cag.link import facility_key  # noqa: E402

# Spellings the reports use that the facility pipeline's alias table does not
# hold. Kept here, not in eda/reference/district_aliases.csv, because that file
# drives the facility build and these are audit-report usages: an abbreviation,
# a district named by its headquarters town, a pre-2024 name.
CAG_DISTRICT_ALIASES = {
    ("CHHATTISGARH", "GPM"): "Gaurela-Pendra-Marwahi",
    ("CHHATTISGARH", "BASTER"): "Bastar",
    ("CHHATTISGARH", "BAIKUNTHPUR"): "Korea",
    ("CHHATTISGARH", "AMBIKAPUR"): "Surguja",
    ("CHHATTISGARH", "JAGDALPUR"): "Bastar",
    ("CHHATTISGARH", "DKSPGIRAIPUR"): "Raipur",
    ("ODISHA", "BOLANGIR"): "Balangir",
    ("ODISHA", "BERHAMPUR"): "Ganjam",
    ("ODISHA", "BURLA"): "Sambalpur",
    ("ODISHA", "BARIPADA"): "Mayurbhanj",
    ("ODISHA", "BHUBANESWAR"): "Khordha",
    ("ODISHA", "BBSR"): "Khordha",
    ("ODISHA", "ROURKELA"): "Sundargarh",
    ("ODISHA", "KALAHANDI"): "Kalahandi",
    ("TAMIL NADU", "KANCHIPURAM"): "Kancheepuram",
    ("TAMIL NADU", "NAGERCOIL"): "Kanniyakumari",
    ("TAMIL NADU", "PERUNDURAI"): "Erode",
    ("TAMIL NADU", "TRICHY"): "Tiruchirappalli",
    ("TAMIL NADU", "DINDUGUL"): "Dindigul",
    ("ASSAM", "SIBSAGAR"): "Sivasagar",
    ("ASSAM", "KARIMGANJ"): "Sribhumi",
    ("ASSAM", "KAMRUPM"): "Kamrup Metro",
    ("ASSAM", "KAMRUPR"): "Kamrup",
}

# Hospitals the Odisha tables list among the 32 DHHs that are not a district's DHH.
# Value: entity id, display name, district, the keys its facility rows may carry.
NAMED_HOSPITALS = {
    ("OD", "CAPITALHOSPITAL"): (
        "OD-HOSP-CAPITAL-BHUBANESWAR",
        "Capital Hospital, Bhubaneswar",
        "Khordha",
        ("CAPITAL", "CAPITALBHUBANESWAR"),
    ),
    ("OD", "CAPITALHOSPITALBBSR"): (
        "OD-HOSP-CAPITAL-BHUBANESWAR",
        "Capital Hospital, Bhubaneswar",
        "Khordha",
        ("CAPITAL", "CAPITALBHUBANESWAR"),
    ),
    ("OD", "RGHROURKELA"): (
        "OD-HOSP-RGH-ROURKELA",
        "Rourkela Government Hospital (RGH), Rourkela",
        "Sundargarh",
        ("RGH", "RGHROURKELA"),
    ),
}

# District hospitals a table lists by the town they stand in, not by the district.
DH_TOWN_LABELS = {("CHHATTISGARH", "BAIKUNTHPUR")}

# Other names a district's hospital goes by in the facility list: the town it
# stands in where that is not the district's name, the person it is named for, a
# spelling. Each was read off the facility rows of that district; none is guessed
# from the audit report alone.
DH_ALSO = {
    ("CG", "Janjgir-Champa"): ("Janjgir",),
    ("CG", "Bastar"): ("Jagdalpur", "Maharani", "Maharani Jagdalpur"),
    ("CG", "Kabeerdham"): ("Kawardha",),
    ("CG", "Gaurela-Pendra-Marwahi"): ("Pendra", "Gaurela", "GPM"),
    ("CG", "Jashpur"): ("Jashpurnagar", "Jashpur Nagar"),
    ("OD", "Kalahandi"): ("Bhawanipatna",),
    ("OD", "Kandhamal"): ("Phulbani",),
    ("OD", "Mayurbhanj"): ("Baripada",),
    ("OD", "Gajapati"): ("Paralakhemundi",),
    ("OD", "Ganjam"): ("Chhatrapur", "City"),
    ("OD", "Cuttack"): ("City",),
    ("OD", "Khordha"): ("Khurda", "Khorda"),
    ("OD", "Boudh"): ("Baudh",),
    ("OD", "Kendrapara"): ("Kendrapada", "Kenrdapada"),
    ("AS", "Cachar"): ("Silchar",),
    ("AS", "Sonitpur"): ("Tezpur",),
    ("AS", "Darrang"): ("Mangaldai",),
    ("AS", "Lakhimpur"): ("North Lakhimpur",),
    ("AS", "Karbi Anglong"): ("Diphu",),
    ("AS", "Dima Hasao"): ("Haflong",),
    ("AS", "Kamrup Metro"): ("Sonapur",),
    ("AS", "Sribhumi"): ("Karimganj",),
    ("AS", "Nagaon"): ("Bhogeswari Phukanani", "Bhugeswari Phukanoni"),
    ("AS", "Kokrajhar"): ("RNB", "RNB Kokrajhar", "Rupnath Brahma"),
    ("AS", "Golaghat"): ("Swahid Kushal Konwar",),
    ("AS", "Chirang"): ("JSB", "Jwhwlao Swmla Brahma"),
    ("AS", "Kamrup"): ("Tularam Bafna",),
    ("AS", "Barpeta"): ("Barpeta Kalgachia",),
    ("TN", "The Nilgiris"): ("Udhagamandalam", "Uthagamandalam", "Ooty"),
}
# Words a college's facility rows use that its audit names do not: the founder it
# is named for, an acronym, the district it serves.
COLLEGE_ALSO = {
    ("CG", "BILASPUR"): "CIMS Chhattisgarh",
    ("CG", "RAIPUR"): "Pt Jawaharlal Nehru JNM Dr Bhimrao Ambedkar BRAM Mekahara",
    ("CG", "JAGDALPUR"): "Baliram Kashyap BRK",
    ("CG", "RAJNANDGAON"): "Bharat Ratna Atal Bihari Vajpayee Vajpyee",
    (
        "CG",
        "DKSPGIRAIPUR",
    ): "DKS Dau Kalyan Singh Post Graduate Super Speciality Specialty PGI",
    ("TN", "PERUNDURAI"): "IRT Erode",
    ("TN", "TRICHY"): "KAPV Tiruchirappalli Tiruchirapalli",
    ("OD", "BURLA"): "VSS VIMSAR Sambalpur",
}
# Printed 'names' that are not names: Appendix I of the Assam report prints the
# Chirang hospital's name in a font whose text layer is not readable.
NOT_A_NAME = {"WHWLSOSWMBLABASUMATARY"}
COLLEGE_DISPLAY = {
    ("CG", "DKSPGIRAIPUR"): "DKS Post Graduate Institute and Research Centre, Raipur"
}

# A college the tables name two ways that share no place name.
MCH_ALIAS = {("TN", "ERODE"): "PERUNDURAI"}
# Places with more than one college: these are told apart by their full names.
MCH_MULTI = {("OD", "BHUBANESWAR"), ("TN", "CHENNAI"), ("TN", "COIMBATORE")}

DH_PREFIX = {
    "CG": "District Hospital",
    "OD": "District Headquarter Hospital",
    "TN": "District Headquarters Hospital",
    "AS": "District Hospital",
}
SAMPLE_KIND = {
    "GMCH": "MEDICAL_COLLEGE",
    "MCH": "MEDICAL_COLLEGE",
    "DHQH": "DISTRICT_HOSPITAL",
    "DHH": "DISTRICT_HOSPITAL",
    "DH": "DISTRICT_HOSPITAL",
    "TKH": "SUB_DISTRICT_HOSPITAL",
    "NTKH": "SUB_DISTRICT_HOSPITAL",
    "CHC": "CHC",
    "BPHC": "PHC",
    "PHC": "PHC",
    "UPHC": "PHC",
    "APHC": "PHC",
    "Urban PHC": "PHC",
}
SAMPLE_LABEL = {
    "TKH": "Taluk Hospital",
    "NTKH": "Non-Taluk Hospital",
    "BPHC": "Block PHC",
    "UPHC": "Upgraded PHC",
    "APHC": "Additional PHC",
    "Urban PHC": "Urban PHC",
    "PHC": "PHC",
}
_TYPE_PREFIX = re.compile(
    r"^\s*(DHQH|NTKH|TKH|GMCH|MCH|CHC|BPHC|UPHC|APHC|PHC|DHH|DH|SDH)\s*,\s*(.+)$"
)


# ------------------------------------------------------------------ names


def name_key(text):
    """Upper-case letters and digits only: spacing, hyphen wraps and punctuation
    never tell two names apart."""
    return re.sub(r"[^A-Z0-9]", "", (text or "").upper())


def split_place(text):
    """'Coimbatore (Pollachi)' -> ('Coimbatore', 'Pollachi'); 'Angul' -> ('Angul', '')."""
    m = re.fullmatch(r"\s*(.*?)\s*\((.*?)\)\s*", text or "")
    if not m:
        return (text or "").strip(), ""
    return m.group(1).strip(), re.sub(r"-\s+", "", m.group(2)).strip()


def place_of(name):
    """The place a college is named for: what follows the last comma, or the whole name."""
    return (name or "").rsplit(",", 1)[-1].strip()


def type_prefix(name):
    """'DHQH, Cheyyar' -> ('DHQH', 'Cheyyar'); 'Cheyyar' -> ('', 'Cheyyar')."""
    m = _TYPE_PREFIX.match(name or "")
    return (m.group(1), m.group(2).strip()) if m else ("", (name or "").strip())


def sample_match(printed, units, types):
    """The audit-list unit a printed name refers to, among units of the given
    types, or None. Units are (district, name, type)."""
    prefix, bare = type_prefix(printed)
    want = name_key(bare)
    best, best_score = None, 0
    for unit in units:
        if unit[2] not in types or (prefix and unit[2] != prefix):
            continue
        outer, _ = split_place(unit[1])
        variants = {
            unit[1],
            outer,
            unit[1].replace(" Town", ""),
            outer.replace(" Town", ""),
        }
        score = max(fuzz.ratio(want, name_key(v)) for v in variants)
        if score > best_score:
            best, best_score = unit, score
    return best if best_score >= 85 else None


# -------------------------------------------------------------- districts


class Places:
    """Printed district names -> LGD districts."""

    def __init__(self):
        self.lgd = L.load_lgd()
        self.idx = L._Index(self.lgd)
        self.aliases = L.load_aliases(self.lgd)
        self.name_of = dict(zip(self.lgd["district_code"], self.lgd["district_name"]))
        self.code_of = {
            (sk, sq): c
            for sk, sq, c in zip(
                self.lgd["state_key"],
                self.lgd["district_sq"],
                self.lgd["district_code"],
            )
        }

    def _one(self, state, text):
        text = re.sub(r"[®*†‡#$@]", "", text or "")
        text = re.sub(r"\s*-\s+", "", text)  # a wrapped label: 'Dante - wada'
        key = L._key(text)
        if not key:
            return None, "", "unresolved"
        target = CAG_DISTRICT_ALIASES.get((state, key.replace(" ", "")))
        if target:
            return int(self.code_of[(state, L._squash(target))]), target, "cag_alias"
        code, method = L._match_name(state, key, self.idx, self.aliases)
        if code == "split":  # an old name: its principal successor
            code, method = method[0], "alias_split_first"
        if code is None:
            return None, "", "unresolved"
        return int(code), self.name_of[code], method

    def district(self, state, printed):
        """(lgd code, lgd name, method), or (None, '', 'unresolved')."""
        outer, inner = split_place(printed)
        if inner:
            # 'Kamrup(M)' is one name, not a district and its town: aliases see it whole
            target = CAG_DISTRICT_ALIASES.get((state, name_key(printed)))
            if target:
                return (
                    int(self.code_of[(state, L._squash(target))]),
                    target,
                    "cag_alias",
                )
        for part in ([printed] if not inner else [outer, inner]):
            hit = self._one(state, part)
            if hit[0] is not None:
                return hit
        return None, "", "unresolved"


# --------------------------------------------------------------- entities


class Builder:
    """Gives every (table, printed district, block, name) an entity."""

    def __init__(self, places=None):
        self.places = places or Places()
        self.entities = {}

    def _put(self, eid, **fields):
        e = self.entities.setdefault(
            eid,
            {
                "entity_id": eid,
                "report_key": "",
                "state": "",
                "level": "",
                "entity_type": "",
                "name": "",
                "district": "",
                "lgd_district_code": "",
                "district_method": "",
                "town": "",
                "block": "",
                "name_key": "",
                "alt_keys": set(),
                "district_keys": set(),
                "names_printed": set(),
                "tables": set(),
                "audited": False,
                "sample_type": "",
            },
        )
        for k, v in fields.items():
            if isinstance(e[k], set):
                e[k] |= set(v)
            elif v not in ("", None) and e[k] in ("", None, False):
                e[k] = v
        return eid

    def _rename(self, eid, name, longer_only=False):
        """Replace the display name: a hospital's own name beats a generic one, and
        of two printed names of a college the fuller one is kept."""
        e = self.entities[eid]
        if name and (not longer_only or len(name) > len(e["name"])):
            e["name"] = name

    # ---- one entity type each

    def _district(self, rk, state, printed):
        code, name, method = self.places.district(state, printed)
        if code is None:
            return self._put(
                f"{rk}-NOTDISTRICT-{name_key(printed) or 'BLANK'}",
                report_key=rk,
                state=state,
                level="OTHER",
                entity_type="NOT_A_DISTRICT",
                name=printed,
                district_method=method,
            )
        return self._put(
            f"LGD-{code}",
            state=state,
            level="DISTRICT",
            entity_type="DISTRICT",
            name=name,
            district=name,
            lgd_district_code=code,
            district_method=method,
            name_key=name_key(name),
        )

    def _hospital(self, rk, state, label, proper="", town=""):
        named = NAMED_HOSPITALS.get((rk, name_key(label)))
        if named:
            eid, name, district, alt = named
            code, dname, method = self.places.district(state, district)
            # known by its own name only: the town is in the name, and is not a key
            return self._put(
                eid,
                report_key=rk,
                state=state,
                level="FACILITY",
                entity_type="DISTRICT_HOSPITAL",
                name=name,
                district=dname,
                lgd_district_code=code,
                district_method=method,
                name_key=facility_key(label),
                alt_keys=set(alt),
            )
        code, dname, method = self.places.district(state, label)
        outer, inner = split_place(label)
        if code is None:
            return self._put(
                f"{rk}-DH-X-{name_key(label)}",
                report_key=rk,
                state=state,
                level="FACILITY",
                entity_type="DISTRICT_HOSPITAL",
                name=f"{DH_PREFIX[rk]}, {label}",
                district_method=method,
                name_key=name_key(label),
            )
        if not town:
            town = self._town(state, label, code)
        if name_key(proper) in NOT_A_NAME:
            proper = ""
        eid = self._put(
            f"{rk}-DH-{code}",
            report_key=rk,
            state=state,
            level="FACILITY",
            entity_type="DISTRICT_HOSPITAL",
            name=f"{DH_PREFIX[rk]}, {dname}",
            district=dname,
            lgd_district_code=code,
            district_method=method,
            town=town if name_key(town) != name_key(dname) else "",
            name_key=name_key(dname),
            district_keys={name_key(outer)}
            - (
                {""}
                if not self._whole_alias(state, label)
                and not self._town(state, label, code)
                else {name_key(outer)}
            ),
            alt_keys={facility_key(proper), name_key(town)}
            | {facility_key(t) for t in DH_ALSO.get((rk, dname), ())} - {""},
        )
        e = self.entities[eid]
        if proper:
            e["proper"] = proper
        self._rename(
            eid,
            (
                f"{e['proper']}, {dname}"
                if e.get("proper")
                else f"{DH_PREFIX[rk]}, {dname}"
                + (f" (at {e['town']})" if e["town"] else "")
            ),
        )
        return eid

    @staticmethod
    def _whole_alias(state, label):
        return (state, name_key(label)) in CAG_DISTRICT_ALIASES

    def _town(self, state, label, code):
        """The town a district-hospital label names, if it names one: the bracketed
        part of 'Coimbatore (Pollachi)', or a label that is itself a town."""
        if (state, name_key(label)) in DH_TOWN_LABELS:
            return label
        if self._whole_alias(state, label):
            return ""
        outer, inner = split_place(label)
        if inner and len(inner) >= 3:
            if self.places._one(state, inner)[0] != code:
                return inner
            if self.places._one(state, outer)[0] != code:
                return outer
        return ""

    def _centre(self, rk, state, kind, district, block, name, label=None):
        code, dname, method = self.places.district(state, district)
        mid = f"{name_key(block)}-" if block else ""
        # 'Pali (B)': the roster's bracketed letter tells two villages apart; the
        # facility list usually has the bare name, so that is a second key
        bare = name_key(re.sub(r"\([^)]*\)", " ", name))
        return self._put(
            f"{rk}-{kind}-{code or 'X'}-{mid}{name_key(name)}",
            report_key=rk,
            state=state,
            level="FACILITY",
            entity_type=kind,
            name=f"{label or kind} {name}",
            district=dname,
            lgd_district_code=code,
            district_method=method,
            block=block,
            name_key=name_key(name),
            alt_keys={bare} - {"", name_key(name)},
        )

    def _college(self, rk, state, printed):
        place = place_of(printed)
        pkey = MCH_ALIAS.get((rk, name_key(place)), name_key(place))
        key = name_key(printed) if (rk, pkey) in MCH_MULTI else pkey
        code, dname, method = self.places.district(state, place)
        if "," not in printed and rk == "CG":  # Table 2.11 lists colleges by town alone
            printed = COLLEGE_DISPLAY.get(
                (rk, key), f"Government Medical College Hospital, {printed}"
            )
        eid = self._put(
            f"{rk}-MCH-{key}",
            report_key=rk,
            state=state,
            level="FACILITY",
            entity_type="MEDICAL_COLLEGE",
            name=printed,
            district=dname,
            lgd_district_code=code,
            district_method=method,
            town=place,
            name_key=pkey,
            alt_keys={name_key(printed)},
        )
        self._rename(eid, printed, longer_only=True)
        return eid

    def _sampled(self, rk, state, printed, types):
        unit = sample_match(printed, specs.SAMPLE[rk]["units"], types)
        if unit is None:
            return self._put(
                f"{rk}-UNLISTED-{name_key(printed)}",
                report_key=rk,
                state=state,
                level="FACILITY",
                entity_type="UNKNOWN",
                name=printed,
                name_key=name_key(printed),
            )
        return self.unit(rk, state, unit)

    def unit(self, rk, state, unit):
        """The entity of an audit-list unit (district, name, type)."""
        district, name, utype = unit
        kind = SAMPLE_KIND[utype]
        if kind == "MEDICAL_COLLEGE":
            eid = self._college(rk, state, name)
        elif kind == "DISTRICT_HOSPITAL":
            eid = self._hospital(
                rk,
                state,
                district,
                town=name if name_key(name) != name_key(district) else "",
            )
        elif kind == "SUB_DISTRICT_HOSPITAL":
            code, dname, method = self.places.district(state, district)
            eid = self._put(
                f"{rk}-SDH-{name_key(name)}",
                report_key=rk,
                state=state,
                level="FACILITY",
                entity_type=kind,
                name=f"{SAMPLE_LABEL[utype]}, {name}",
                district=dname,
                lgd_district_code=code,
                district_method=method,
                town=name,
                name_key=name_key(split_place(name)[0]),
            )
        else:
            eid = self._centre(
                rk, state, kind, district, "", name, label=SAMPLE_LABEL.get(utype, kind)
            )
            outer, inner = split_place(name)
            self._put(
                eid,
                alt_keys={name_key(outer), name_key(outer.replace(" Town", ""))} - {""},
            )
        return eid

    # ---- public

    def entity(self, spec, district, block, name):
        rk, state = spec.report, specs.REPORTS[spec.report]["state"]
        kind = spec.entity_type
        if kind == "DISTRICT":
            eid = self._district(rk, state, name or district)
        elif kind == "DISTRICT_HOSPITAL":
            own_name = (
                spec.name is not None
                and spec.district is not None
                and spec.name != spec.district
            )
            eid = self._hospital(
                rk, state, district or name, proper=name if own_name else ""
            )
        elif kind in ("CHC", "PHC"):
            eid = self._centre(
                rk, state, kind, district, block if spec.block is not None else "", name
            )
        elif kind == "MEDICAL_COLLEGE":
            eid = self._college(rk, state, name)
        elif kind == "SAMPLED":
            eid = self._sampled(rk, state, name, spec.sample_types)
        else:
            raise ValueError(f"{spec.id}: no rule for entity type {kind!r}")
        self._put(eid, names_printed={name or district} - {""}, tables={spec.id})
        return eid

    def mark_sample(self):
        """Flag every unit on each report's audit list, creating it if no table names it."""
        for rk, sample in specs.SAMPLE.items():
            state = specs.REPORTS[rk]["state"]
            for unit in sample["units"]:
                eid = self.unit(rk, state, unit)
                self._put(eid, audited=True, sample_type=unit[2])

    def rows(self):
        out = []
        for e in sorted(
            self.entities.values(),
            key=lambda e: (e["state"], e["level"], e["entity_id"]),
        ):
            row = {k: v for k, v in e.items() if k in FIELDS}
            for k in ("alt_keys", "district_keys", "names_printed", "tables"):
                row[k] = "|".join(sorted(e[k]))
            row["audited"] = int(bool(e["audited"]))
            out.append(row)
        return out


FIELDS = [
    "entity_id",
    "report_key",
    "state",
    "level",
    "entity_type",
    "name",
    "district",
    "lgd_district_code",
    "district_method",
    "town",
    "block",
    "audited",
    "sample_type",
    "name_key",
    "alt_keys",
    "district_keys",
    "names_printed",
    "tables",
]
