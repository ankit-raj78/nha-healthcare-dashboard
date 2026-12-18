"""Audit facility -> facility_uid in the merged facility list.

The audit tables give a name and a district, never a coordinate or an id, so the
link is by name within the district. Three things about the facility list shape
the rules:

- It still holds duplicates of public facilities (about 455 CHC rows in
  Chhattisgarh for 172 CHCs), so one audit facility links to EVERY row that is
  that facility. A link is "these rows are this facility", not "this is the row".
- Its district comes from its sources and is sometimes wrong. NHA has no rows at
  all for Baloda Bazar, Kanker or Dantewada: it files them under Balod and Bastar
  (load.py lists these as one family). Beyond that, a hospital or CHC with no
  match in its own district is linked to a row elsewhere in the state only when
  the name matches exactly and no other audit facility of that type shares it. A
  PHC never is: village names repeat.
- A blood bank, a pharmacy or a therapy centre carries its host hospital's name.
  Rows are compared on the whole name minus type words, never on a substring, and
  only against rows of a compatible type.

How a link was made is in `link_method`:

    district_name_exact     same name, same district family
    district_name_folded    same once doubled and interchangeable vowels are folded
                            (ALNAAR / ALNAR, SEEPAT / SIPAT)
    district_name_fuzzy     one or two letters apart; `name_similarity` says how far
    state_name_exact_other_district   same name, filed under an unrelated district
    college_name_words      every distinctive word of the row belongs to the college
    district_only_college   an unnamed 'Government Medical College' row in a district
                            with one government college

Nobody has checked these links by hand. The method and similarity are there so
that someone can, starting with the fuzzy ones.
"""

import re

from rapidfuzz import fuzz

FUZZY_MIN = 90  # DEVRIBANGLA / DEORIBANGLA is 91; DONDI / DONDILOHARA is 62
FUZZY_MIN_LONG = (
    85  # KHARANGA / KHARENGA: allowed for long names that start and end alike
)
LONG_NAME = 7
FUZZY_MIN_LEN = 5  # shorter names differ by one letter too easily
FUZZY_MAX_LEN_DIFF = 2

# Words that say what kind of facility a row is, not which one.
DROP = {
    "CHC",
    "PHC",
    "UPHC",
    "BPHC",
    "APHC",
    "HWC",
    "COMMUNITY",
    "PRIMARY",
    "HEALTH",
    "CENTRE",
    "CENTER",
    "WELLNESS",
    "AND",
    "DISTRICT",
    "HOSPITAL",
    "HOSP",
    "DH",
    "DHH",
    "DHQH",
    "GHQH",
    "GH",
    "HQ",
    "HEAD",
    "QUARTERS",
    "QUARTER",
    "HEADQUARTERS",
    "HEADQUARTER",
    "GOVERNMENT",
    "GOVT",
    "CIVIL",
    "CH",
    "THE",
    "OF",
    "AT",
    "SDH",
    "TKH",
    "NTKH",
    "TALUK",
    "AAM",
    "AB",
}
DROP_COLLEGE = DROP | {
    "MEDICAL",
    "MEDL",
    "MED",
    "COLLEGE",
    "COLL",
    "MCH",
    "GMCH",
    "GMC",
    "INSTITUTE",
    "SCIENCES",
    "SCIENCE",
    "RESEARCH",
    "GENERAL",
    "HL",
    "HSP",
    "HOPL",
    "GOVERNEMENT",
    "GOVERMENT",
    "FORMERLY",
    "PT",
    "PANDIT",
    "DR",
    "SHRI",
    "SRI",
    "LATE",
    "SMT",
    "MEMORIAL",
    "ASSOCIATED",
    "AFFILIATED",
    "ATTACHED",
    "FOR",
    "TN",
    "STATE",
}
# A row with one of these words is a unit beside the college, not the college.
_NOT_THE_COLLEGE = re.compile(
    r"AYURVED|DENTAL|NURSING|HOMOEO|HOMEO|UNANI|SIDDHA|PHARMACY|AMRIT|AYUSH|VETERINARY|PERIPHERAL"
    r"|\bPPC\b|BLOOD|\bWING\b|\bUHP\b|\bESI[CS]?\b(?!.*COIMBATORE)",
    re.I,
)

_COLLEGE_WORD = re.compile(
    r"MEDICAL|\bMEDL?\b|\bG?MCH?\b|\bGMC\b|COLLEGE|\bCOLL\b|INSTITUTE", re.I
)

TYPE_OK = {
    "CHC": {"CHC"},
    "PHC": {"PHC", "WELLNESS_CENTRE"},
    "SUB_DISTRICT_HOSPITAL": {"SUB_DISTRICT_HOSPITAL", "HOSPITAL", "DISTRICT_HOSPITAL"},
    "DISTRICT_HOSPITAL": {"DISTRICT_HOSPITAL", "HOSPITAL", "MEDICAL_COLLEGE"},
    "MEDICAL_COLLEGE": {"MEDICAL_COLLEGE", "HOSPITAL", "DISTRICT_HOSPITAL"},
}
# An exact name filed under another district is taken only for facility types
# with few, distinctly named members in a state. Village names repeat, so a PHC
# is never matched outside its own district family.
OTHER_DISTRICT_OK = {"CHC", "DISTRICT_HOSPITAL", "SUB_DISTRICT_HOSPITAL"}
_PHC_WORD = re.compile(r"\bU?PHC\b|PRIMARY", re.I)
_DH_WORD = re.compile(
    r"DISTRICT|\bDHH?\b|\bDHQH?\b|\bGHQH\b|HEAD\s*QUARTER|\bHQ\b", re.I
)
_DOTTED = re.compile(r"\b([A-Z])\.\s*([A-Z])\.(?:\s*([A-Z])\.)?")
_GLUED = re.compile(r"^(CHC|PHC|UPHC|HWC)(?=[A-Z]{5,}$)")
_BRACKET = re.compile(r"\([^)]*\)")


# ------------------------------------------------------------------ names


def facility_tokens(name, drop=DROP):
    """The words of a name that say which facility it is. 'C.H.C.' and
    'CHCJAIJAIPUR' are read as the type word they contain, and a run of single
    letters is one word: 'S M DEV' -> SM, DEV."""
    up = _DOTTED.sub(
        lambda m: "".join(g for g in m.groups() if g) + " ", (name or "").upper()
    )
    words = [_GLUED.sub("", w) for w in re.sub(r"[^A-Z0-9]+", " ", up).split()]
    out, run = [], ""
    for w in words + [""]:
        if len(w) == 1 and w.isalpha():
            run += w
            continue
        if run:
            out.append(run)
            run = ""
        if w:
            out.append(w)
    return [w for w in out if w not in drop]


def facility_key(name, drop=DROP):
    """The name with type words removed, letters and digits only."""
    return "".join(facility_tokens(name, drop))


def facility_keys(name, drop=DROP):
    """The key, and the key without any bracketed qualifier: 'CHC Saja (Block PHC Saja)'."""
    return {
        facility_key(name, drop),
        facility_key(_BRACKET.sub(" ", name or ""), drop),
    } - {""}


def fold(key):
    """A key with the spellings Hindi and Tamil names vary in folded together:
    doubled letters, EE/I/E and OO/U/O, W/V, Z/J."""
    k = key.replace("EE", "I").replace("OO", "U")
    k = k.translate(str.maketrans("EOWZ", "IUVJ"))
    return re.sub(r"(.)\1+", r"\1", k)


def _numbers(key):
    """Numbers in a name, as numbers: 'BHILAI3' and 'BHILAI03' agree, 'BHILAI' does not."""
    return tuple(int(n) for n in re.findall(r"\d+", key))


def _close(a, b):
    """Similarity of two keys if they may be the same name misspelt, else 0."""
    if min(len(a), len(b)) < FUZZY_MIN_LEN or abs(len(a) - len(b)) > FUZZY_MAX_LEN_DIFF:
        return 0.0
    if _numbers(a) != _numbers(b):
        return 0.0
    sim = fuzz.ratio(a, b)
    if sim >= FUZZY_MIN:
        return sim
    if (
        sim >= FUZZY_MIN_LONG
        and min(len(a), len(b)) >= LONG_NAME
        and a[0] == b[0]
        and a[-1] == b[-1]
    ):
        return sim
    return 0.0


# ------------------------------------------------------------------ rules


def _compatible(entity, row):
    etype, ftype = entity["entity_type"], row["facility_type"]
    if ftype not in TYPE_OK.get(etype, ()):
        return False
    private = str(row.get("ownership") or "").startswith("PRIVATE")
    if etype == "PHC" and ftype == "WELLNESS_CENTRE":
        return bool(_PHC_WORD.search(row["name"] or ""))
    if etype in ("DISTRICT_HOSPITAL", "SUB_DISTRICT_HOSPITAL", "MEDICAL_COLLEGE"):
        # a public hospital: a private row, or an unlabelled plain 'hospital', is not it
        if private:
            return False
        return ftype != "HOSPITAL" or row.get("ownership") == "GOVERNMENT"
    return not private


def _town(entity):
    return re.sub(r"[^A-Z0-9]", "", (entity.get("town") or "").upper())


def _district_keys(entity):
    """The keys that are only the district's name, in LGD's spelling and the report's."""
    if entity["entity_type"] != "DISTRICT_HOSPITAL":
        return set()
    return ({entity.get("name_key") or ""} | set(entity.get("district_keys") or ())) - {
        ""
    }


def _keys(entity):
    return (
        {entity.get("name_key") or "", _town(entity)}
        | set(entity.get("alt_keys") or ())
        | set(entity.get("district_keys") or ())
    ) - {""}


def _names_the_hospital(entity, row, shared):
    """A district hospital that stands in another town is matched by that town.
    A row carrying only the district's name must say it is the district hospital:
    in Tamil Nadu the district's name is usually a different hospital's town."""
    if entity["entity_type"] != "DISTRICT_HOSPITAL" or not _town(entity):
        return True
    if shared - _district_keys(entity):  # matched on the town or a name of its own
        return True
    return bool(_DH_WORD.search(row["name"] or ""))


def _row(entity, row, sim, method):
    return {
        "entity_id": entity["entity_id"],
        "facility_uid": row["facility_uid"],
        "link_method": method,
        "name_similarity": sim,
        "facility_name": row["name"],
    }


def _link_college(entity, facilities, family):
    """A college is matched on words, not on one key: its rows are named for the
    founder, the town, an acronym or nothing at all."""
    tokens, core = entity.get("tokens") or set(), entity.get("core") or set()
    place = entity.get("place") or set()
    out = []
    for row in facilities:
        if not _compatible(entity, row) or _NOT_THE_COLLEGE.search(row["name"] or ""):
            continue
        words = {w for w in facility_tokens(row["name"], DROP_COLLEGE) if len(w) > 1}
        home = row["lgd_district_code"] in family
        nowhere = (
            row["lgd_district_code"] is None
            or row["lgd_district_code"] != row["lgd_district_code"]
        )
        if not words:
            if (
                home
                and entity.get("sole_in_district")
                and row["facility_type"] == "MEDICAL_COLLEGE"
                and row.get("ownership") == "GOVERNMENT"
            ):
                out.append(_row(entity, row, 90.0, "district_only_college"))
        elif not (_COLLEGE_WORD.search(row["name"]) or words - place):
            continue  # a row that names only the town is the town's hospital, not the college
        elif words <= tokens and (home or nowhere):
            out.append(
                _row(
                    entity,
                    row,
                    100.0 if core and core <= words else 95.0,
                    "college_name_words",
                )
            )
    return out


def link_entity(entity, facilities, family, unique_in_state=False):
    """Links for one audit facility among the facility rows of its state.

    family           LGD codes that count as the entity's district (itself, and
                     districts since carved out of it or filed under it)
    unique_in_state  no other audit facility of this type has this name, so an
                     exact match filed under another district may be taken
    """
    if entity["entity_type"] == "MEDICAL_COLLEGE":
        return _link_college(entity, facilities, family)
    keys = _keys(entity)
    folded = {fold(k) for k in keys}
    fuzzy_ok = entity["entity_type"] in ("CHC", "PHC", "SUB_DISTRICT_HOSPITAL")
    near, far = [], []
    for row in facilities:
        if not _compatible(entity, row):
            continue
        rkeys = row.get("keys") or facility_keys(row["name"])
        if not rkeys:
            continue
        home = row["lgd_district_code"] in family
        if rkeys & keys:
            if not _names_the_hospital(entity, row, rkeys & keys):
                continue
            (near if home else far).append(
                _row(
                    entity,
                    row,
                    100.0,
                    (
                        "district_name_exact"
                        if home
                        else "state_name_exact_other_district"
                    ),
                )
            )
        elif home and fuzzy_ok and {fold(k) for k in rkeys} & folded:
            near.append(_row(entity, row, 99.0, "district_name_folded"))
        elif home and fuzzy_ok:
            sim = max(_close(k, rk) for k in keys for rk in rkeys)
            if sim:
                near.append(_row(entity, row, round(sim, 1), "district_name_fuzzy"))
    return near or (
        far if unique_in_state and entity["entity_type"] in OTHER_DISTRICT_OK else []
    )


def resolve_conflicts(links):
    """A facility row is one facility: where two audit facilities of one type
    claim it, the closer name keeps it and an equal claim keeps neither."""
    by_row = {}
    for l in links:
        by_row.setdefault((l["facility_uid"], l["entity_type"]), []).append(l)
    kept, dropped = [], []
    for claims in by_row.values():
        claims.sort(key=lambda l: -l["name_similarity"])
        if (
            len(claims) > 1
            and claims[0]["name_similarity"] == claims[1]["name_similarity"]
        ):
            dropped += claims
        else:
            kept.append(claims[0])
            dropped += claims[1:]
    return kept, dropped
