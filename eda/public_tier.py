#!/usr/bin/env python
"""
v3: one-to-one matching of public-tier facilities across sources.

v2 assumes that two sources place one facility within about 150 m of each other.
On the public tiers they do not. NHA, PM-JAY, NIN and the PHC and CHC files each
list the same PHC and put it hundreds of metres to kilometres apart, and a PHC is
named after its village, which is one word. v2 lets a one-word name merge only
within 150 m, so Dhamtari district, which has 24 PHCs, came out with 76.

What the pairwise rules cannot use is that a district has only a few dozen
facilities of each tier and each source lists each of them once. So this pass
works inside one district and one tier, on the facilities v2 has already built,
and pairs them across sources one-to-one:

    R11_PUBLIC_NAME      the same place name
    R12_PUBLIC_SPELLING  a spelling variant of it (KACHANA / KACHNA)
    R13_PUBLIC_NEAREST   a row with no place name and the facility nearest to it

One-to-one is what keeps it safe. A facility never takes a second partner from a
source it already holds a record of, so two PHCs that one source lists
separately can never be merged by a third record that resembles both.

The one exception is a source that lists a facility twice itself. NHA registers
'PHC KUKREL' and 'PRIMARY HEALTH CENTER KUKREL' 600 m apart, and does that about
1,200 times. Two PHCs of one name within 3 km of each other do not happen, so:

    R14_PUBLIC_SAME_SOURCE  one source, the same place name, two good points
                            within 3 km

The thresholds were set on the data, not chosen. For R13: among 1,592 PHC-file
and CHC-file rows whose partner in NHA or NIN is known from a unique shared
name, the nearest same-tier facility was that partner 98% of the time when the
two were each other's nearest, within 2.5 km, and the runner-up was at least
twice as far. Without the mutual and runner-up conditions it was 85% at
1.5 to 2.5 km and 59% at 2.5 to 4 km.
"""

import re

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process

import homogenize as H
import resolve as R

TIERS = (
    "PHC",
    "CHC",
    "SUB_DISTRICT_HOSPITAL",
    "DISTRICT_HOSPITAL",
    "MEDICAL_COLLEGE",
)

D_NAME = (
    20.0  # km: the same name, two good points further apart than this, is left alone
)
D_SPELLING = 3.0  # km: a spelling variant has to be this close
D_NEAREST = 2.5  # km: the furthest a nameless row may be from the facility it joins
NEAREST_MARGIN = 2.0  # ...and the runner-up must be this many times further away
D_AGREE = R.D_NEAR  # km: points this close together are one place, and are averaged
S_SPELLING = 85  # the weakest word of two names must be at least this alike
S_SPELLING_ALONE = 90  # ...and this alike to merge on the name with no distance
LONG_NAME = 9  # letters: a name this long, misspelt, is still the same name
MIN_NAME = 4  # letters: anything shorter is not a place name
S_PREFILTER = 70  # cheap whole-string screen before the word-by-word comparison
RIVAL_MARGIN = 3  # two candidates this close in similarity are rivals
MIN_DISTRICT_POINTS = (
    20  # fewer trusted points than this cannot say where a district is
)

# How often each source's trusted coordinates fall more than 150 km from their own
# district (measured on v2): the PHC and CHC files and PMGSY 0.3%, CGHS 0.6%, NIN
# and CDAC_BB 1.1%, PM-JAY 1.6%, NHA 4.1%. Where two points disagree and nothing
# else separates them, the source earlier in this list is taken.
GEO_RELIABILITY = ["PHC", "PMGSY", "CHC", "CGHS", "NIN", "CDAC_BB", "PMJAY", "NHA"]

# Which type a facility takes when its records disagree. v2 ranks HOSPITAL above
# CHC, so a CHC that one source calls 'Govt Community Hospital' became a
# hospital as soon as that record joined it. A hospital named without its tier,
# merged with records that give the tier, is that tier.
TYPE_RANK = {
    **H.TYPE_RANK,
    "CHC": H.TYPE_RANK["HOSPITAL"],
    "HOSPITAL": H.TYPE_RANK["CHC"],
}

COLUMNS = [
    "i",
    "j",
    "name_sim",
    "dist_km",
    "same_state",
    "same_district",
    "same_pincode",
    "same_phone",
    "generic_name",
    "type_veto",
    "match_rule",
]

# ---------------------------------------------------------------- place names
# The PHC and CHC files name most rows "primary health center" and misspell it
# often enough that the misspellings read as places: PRIMERY (181 rows), HELATH,
# CENTAR, COMUNITY. A token this close to a facility word is that word.
_FACILITY_WORDS = [
    "PRIMARY",
    "HEALTH",
    "CENTRE",
    "CENTER",
    "COMMUNITY",
    "GOVERNMENT",
    "HOSPITAL",
    "DISPENSARY",
    "SUBCENTRE",
]
_S_FACILITY_WORD = 80
# Run together ('PRIMARYHEALTHCENTRE'), or abbreviated.
_FACILITY_STEMS = re.compile(
    r"PRIMARY|HEALTH|CENTRE|CENTER|CENTRES|CENTERS|COMMUNITY|SUB|PHCS?|CHCS?"
)
# Words the files use beside the type that are not places either.
_NOT_A_PLACE = {
    "BUILDING",
    "TYPE",
    "ADD",
    "ADDL",
    "EXTRA",
    "NAVIN",
    "NAVEEN",
    "UPKENDRA",
    "KENDRA",
    "HOMEO",
    "FACILITY",
    "COMPREHENSIVE",
    "UNDER",
    "CONSTRUCTION",
    "AYUSHMAN",
    "BHARAT",
    "ATI",
    "GOV",
    "APCH",
    "APHC",
    "NTPHC",
    "EXTRAPHC",
    # Hindi and Marathi for the same facility words: 'sub swasth centre',
    # 'samudayik swasthya kendra', 'prathmik', 'atirikt' (additional).
    "SWASTH",
    "SWASTHA",
    "SWASTHYA",
    "SWAASTHYA",
    "SWATH",
    "SAMUDAYIK",
    "SAAMUDAAYIK",
    "PRATHMIK",
    "PRATHAMIK",
    "ATIRIKT",
    "ATRIKT",
    "ATRAKIT",
    "ALTERNATE",
    "TALUKA",
    "TALUK",
    "BLOCK",
    "POST",
}
_NOT_ALNUM = re.compile(r"[^A-Z0-9 ]")


def _is_facility_word(token):
    if token in H.GENERIC_NAME_WORDS or token in _NOT_A_PLACE:
        return True
    if len(_FACILITY_STEMS.sub("", token)) <= 2:
        return True
    return len(token) >= 4 and any(
        fuzz.ratio(token, w) >= _S_FACILITY_WORD for w in _FACILITY_WORDS
    )


def place_name(text):
    """The part of a name that says where: 'PRIMERY' -> '', 'KHERA' -> 'KHERA'."""
    if not isinstance(text, str) or not text:
        return ""
    tokens = [
        t
        for t in _NOT_ALNUM.sub(" ", text.upper()).split()
        if len(t) > 2 and not _is_facility_word(t)
    ]
    name = " ".join(tokens)
    return name if len(name.replace(" ", "")) >= MIN_NAME else ""


# A name can say that the row is another kind of unit that shares the place: the
# sub-centre attached to a PHC ('SUB CENTER PIYALA PHC SEEKRI'), or the AYUSH
# dispensary on its campus ('AYUSH CENTER AYURVED PHC HIRRI'). The type rules
# read 'PHC' in both and type them as PHCs. They are not the PHC.
_KINDS = [
    (
        "SUB",
        re.compile(
            r"\b(SHC|HSC|SUBCENT(?:RE|ER)|UPKENDRA"
            r"|(?:SUB|UP)\s+(?:HEALTH|CENT(?:RE|ER)|SWASTH\w*))\b"
        ),
    ),
    ("AYUSH", re.compile(r"\b(AYUSH|AYURVED\w*|HOMEO\w*|HOMOEO\w*|UNANI|SIDDHA)\b")),
]
# Filler, and letters left over from a facility abbreviation.
_SHORT_STOP = {"P", "H", "C", "S", "U", "OF", "AT", "IN", "NO", "DR", "ST", "PO"}

# name_core keeps the place and drops the rest, and some of the rest is what
# tells two facilities of one place apart. It drops every word of one or two
# letters ('I.D.H, Puri', the infectious diseases hospital, cleans to PURI, the
# same as the district hospital), NEW and OLD (Ranip and New Ranip are two
# wards), and any word common across the corpus (RAILWAY, EYE, MATERNITY). So
# the full name is read again here, as words.
_ABBREVIATIONS = {
    "UPHC": "URBAN PHC",
    "PUHC": "URBAN PHC",
    "UCHC": "URBAN CHC",
    "UHC": "URBAN HEALTH CENTRE",
    "UHWC": "URBAN HWC",
    "APHC": "ADDITIONAL PHC",
    "BPHC": "BLOCK PHC",
    "MPHC": "MINI PHC",
    "NPHC": "NEW PHC",
    "NTPHC": "NEW PHC",
    "FHC": "PHC",
    "DH": "DISTRICT HOSPITAL",
    "DHH": "DISTRICT HOSPITAL",
    "SDH": "SUB DISTRICT HOSPITAL",
    "CH": "CIVIL HOSPITAL",
    "GH": "GENERAL HOSPITAL",
    "RH": "RURAL HOSPITAL",
    "TH": "TALUKA HOSPITAL",
}
# Words that say what kind of facility a row is and nothing about which one.
_TYPE_WORDS = {
    "PRIMARY",
    "HEALTH",
    "CENTRE",
    "CENTER",
    "COMMUNITY",
    "PHC",
    "CHC",
    "HOSPITAL",
    "GOVT",
    "GOVERNMENT",
    "DISTRICT",
    "CIVIL",
    "GENERAL",
    "RURAL",
    "TALUKA",
    "TALUK",
    "SUB",
    "AND",
    "OF",
    "THE",
    "AT",
    "IN",
}
# Words that make a row a different facility from one of the same place without
# them, whichever source wrote it.
_OTHER_FACILITY = {
    "URBAN",
    "RAILWAY",
    "POLICE",
    "ESI",
    "ESIC",
    "TB",
    "IDH",
    "LEPROSY",
    "MENTAL",
    "EYE",
    "DENTAL",
    "MATERNITY",
    "WOMEN",
    "WOMENS",
    "LADY",
    "CHILDREN",
    "JAIL",
    "MILITARY",
    "CANTONMENT",
    "OLD",
    "II",
    "III",
    "IV",
}
_NEW_OF_WHAT = {"BUILDING", "TYPE", "BLOCK"}  # 'new building' is not a place called New
_type_word_cache = {}


def _is_type_word(token):
    known = _type_word_cache.get(token)
    if known is None:
        known = token in _TYPE_WORDS or (
            len(token) >= 4
            and (
                (
                    _FACILITY_STEMS.search(token) is not None
                    and len(_FACILITY_STEMS.sub("", token)) <= 2
                )
                or any(
                    fuzz.ratio(token, w) >= _S_FACILITY_WORD for w in _FACILITY_WORDS
                )
            )
        )
        _type_word_cache[token] = known
    return known


def _words(name_norm):
    """A name as words: 'I D H' joined to IDH, 'U PHC' and 'UPHC' written out."""
    text = name_norm if isinstance(name_norm, str) else ""
    joined, run = [], ""
    for token in _NOT_ALNUM.sub(" ", text.upper()).split():
        if len(token) == 1 and token.isalpha():
            run += token
            continue
        if run:
            joined.append(run)
            run = ""
        joined.append(token)
    if run:
        joined.append(run)
    words = []
    for k, token in enumerate(joined):
        if token == "U" and k + 1 < len(joined) and joined[k + 1] in ("PHC", "CHC"):
            token = "URBAN"
        words += _ABBREVIATIONS.get(token, token).split()
    return joined, words


def signature(name_norm, numbers=""):
    """What a name says besides the place, as (numbers, other, short, strict).

    numbers  its standalone numbers: ward 4 is not ward 14
    other    words that make it another facility of the same place: URBAN,
             RAILWAY, TB, IDH, OLD, a second unit 'II', or NEW before the place
    short    its one- and two-letter words: Jarve B and Jarve K are two villages
    strict   every word that is not a facility word, run together. Two rows of
             one source are the same facility only if this is the same.
    """
    joined, words = _words(name_norm)
    other = {w for w in words if w in _OTHER_FACILITY}
    for k, w in enumerate(words[:-1]):
        following = words[k + 1]
        if (
            w == "NEW"
            and not _is_type_word(following)
            and following not in _NEW_OF_WHAT
        ):
            other.add("NEW")
    short = {
        t
        for t in joined
        if len(t) <= 2
        and t.isalpha()
        and t not in _ABBREVIATIONS
        and t not in _SHORT_STOP
    }
    strict = "".join(w for w in words if not _is_type_word(w))
    return numbers, frozenset(other), frozenset(short), strict


def kinds(name_norm):
    """Which other kinds of unit a name says it is: SUB, AYUSH, or neither."""
    text = name_norm if isinstance(name_norm, str) else ""
    return frozenset(k for k, pattern in _KINDS if pattern.search(text))


def named_kind(type_canon, name_norm):
    """The type a public-tier row's own name gives it, where that is another kind.

    2,010 rows typed as PHCs, CHCs or district hospitals are named as sub-centres
    or AYUSH dispensaries, and NHA's own type column agrees with the name on
    most of them. A college of ayurveda is still a medical college.
    """
    if type_canon not in TIERS or type_canon == "MEDICAL_COLLEGE":
        return type_canon
    found = kinds(name_norm)
    if "SUB" in found:
        return "SUB_CENTRE"
    return "AYUSH" if "AYUSH" in found else type_canon


def _same_designators(a, b):
    """Two names from different sources may be one facility.

    Their numbers and their other-facility words agree, and so do their short
    words where both have any: 'PHC KHATI TYPE A' in one source is 'PHC KHATI'
    in another, but Jarve B is never Jarve K.
    """
    return a[0] == b[0] and a[1] == b[1] and (not a[2] or not b[2] or a[2] == b[2])


def informative_length(core):
    """How many letters of a name say something: 'PRIMERY' -> 0, 'DUGLI' -> 5.

    The facility takes the name of its most informative record. Counting every
    letter let 'primery health center' outrank 'PHC DUGLI' as the name of the
    facility they were both merged into.
    """
    if not isinstance(core, str):
        return 0
    return sum(len(t) for t in core.split() if not _is_facility_word(t))


def name_votes(facility_uid, name_core):
    """For each record, how many records of its facility give the same place name.

    A facility takes the name most of its records agree on. Taking the longest
    instead let one source's 'csc darbha' name a CHC that three other sources
    call DARBHA, and anything keyed on the name then failed to find it.
    """
    cores = pd.Series(pd.unique(name_core))
    place = pd.Series(name_core).map(dict(zip(cores, cores.map(place_name)))).values
    f = pd.DataFrame({"uid": pd.Series(facility_uid).values, "place": place})
    votes = f.groupby(["uid", "place"])["place"].transform("size")
    return votes.where(f["place"] != "", 0).astype(int)


def is_clean_name(core):
    """True where every word of the name is part of the place: no stray facility word."""
    return bool(core) and place_name(core) == core


def name_similarity(a, b):
    """How alike two place names are, judged by their least alike word.

    Comparing whole strings lets a long shared prefix carry two different
    places: 'AMDAVAD MUNICIPAL CORPORATION RANIP' and '... VASNA' score 92. Word
    by word, RANIP and VASNA are nothing alike. Where the word counts differ
    ('DULHINBAZAR', 'DULHIN BAZAR') the names are compared with the spaces out.
    """
    ja, jb = a.replace(" ", ""), b.replace(" ", "")
    if ja == jb:
        return 100.0
    ta, tb = sorted(a.split()), sorted(b.split())
    if len(ta) == len(tb):
        return float(min(fuzz.ratio(x, y) for x, y in zip(ta, tb)))
    return float(fuzz.ratio(ja, jb))


# ------------------------------------------------------------------ districts
def _district_key(d):
    state = d["state_norm"].fillna("").astype(str)
    district = d["district_canon"].fillna("").astype(str)
    return (state + "|" + district).where(d["district_canon"].notna()).values


def outside_district(d, key=None):
    """True for a trusted point that cannot be in the district its record names.

    There are no boundary polygons, so the district is where its own records are:
    a point further from their median than twice the 90th-percentile distance,
    plus 15 km, is somewhere else. That is loose on purpose. It is meant to catch
    a coordinate in another part of the state, not one across a boundary.
    """
    key = _district_key(d) if key is None else key
    lat, lon = d["latitude"].values.astype(float), d["longitude"].values.astype(float)
    ok = (
        d["geo_trust"].fillna(False).values.astype(bool)
        & np.isfinite(lat)
        & np.isfinite(lon)
        & pd.notna(key)
    )
    f = pd.DataFrame({"k": key[ok], "lat": lat[ok], "lon": lon[ok]})
    ref = f.groupby("k")[["lat", "lon"]].transform("median")
    f["r"] = R.haversine(f["lat"].values, f["lon"].values, ref["lat"], ref["lon"])
    grp = f.groupby("k")["r"]
    limit = 2 * grp.transform(lambda s: s.quantile(0.9)) + 15.0
    enough = grp.transform("size") >= MIN_DISTRICT_POINTS
    out = np.zeros(len(d), dtype=bool)
    out[np.flatnonzero(ok)] = (enough & (f["r"] > limit)).values
    return out


# ---------------------------------------------------------------------- units
class _Unit:
    """One facility as v2 built it: the records of one cluster, summed up."""

    __slots__ = ("sources", "sector", "names", "points", "kinds", "other")

    def __init__(self):
        self.sources = set()
        self.sector = None
        self.names = []  # (place name, record index, signature of the full name)
        self.points = []  # (lat, lon, record index)
        self.kinds = frozenset()  # another kind of unit, by its own name
        self.other = frozenset()  # another facility of the place, by its own name


def _units(d, cluster_id, key, outside):
    """Group the public-tier clusters into blocks of one district and one tier."""
    cluster_id = np.asarray(cluster_id)
    typ = d["type_canon"].values
    on_ladder = pd.Series(typ).isin(list(H.PUBLIC_TIER)).values
    here = pd.Series(typ).isin(TIERS).values
    wanted = np.isin(cluster_id, np.unique(cluster_id[here]))
    rows = np.flatnonzero(wanted)
    if not len(rows):
        return {}

    src = d["source_dataset"].values
    sector = d["sector"].values
    core = d["name_core"].fillna("").values
    norm = d["name_norm"].fillna("").values
    village = d["village_raw"].values
    lat, lon = d["latitude"].values.astype(float), d["longitude"].values.astype(float)
    usable = (
        d["geo_trust"].fillna(False).values.astype(bool)
        & np.isfinite(lat)
        & np.isfinite(lon)
        & ~outside
    )
    numbers = R._name_numbers(norm[rows])

    blocks = {}
    order = rows[np.argsort(cluster_id[rows], kind="stable")]
    num_of = dict(zip(rows, numbers))
    bounds = np.flatnonzero(np.diff(cluster_id[order])) + 1
    for members in np.split(order, bounds):
        tiers = {typ[m] for m in members if on_ladder[m]}
        if len(tiers) != 1:
            continue  # records that disagree on the tier are not this pass's to settle
        (tier,) = tiers
        if tier not in TIERS:
            continue
        keys = pd.Series([key[m] for m in members]).dropna()
        if keys.empty:
            continue
        u = _Unit()
        for m in members:
            u.sources.add(src[m])
            u.kinds |= kinds(norm[m])
            sig = signature(norm[m], num_of[m])
            u.other |= sig[1]
            if sector[m] in ("GOVERNMENT", "PRIVATE"):
                u.sector = sector[m] if u.sector in (None, sector[m]) else "MIXED"
            name = place_name(core[m])
            if not name and not core[m]:
                # PMGSY writes 'community health center' and puts the place in
                # its village column. A row with a name of its own keeps it.
                name = place_name(village[m])
            if name:
                u.names.append((name, int(m), sig))
            if usable[m]:
                u.points.append((lat[m], lon[m], int(m)))
        blocks.setdefault((keys.mode().iloc[0], tier), []).append(u)
    return blocks


def _distance(u, v):
    """The closest the two units' usable points come, and the records they belong to."""
    if not u.points or not v.points:
        return np.nan, None, None
    best = (np.inf, None, None)
    for la, lo, i in u.points:
        for lb, lob, j in v.points:
            km = float(R.haversine(la, lo, lb, lob))
            if km < best[0]:
                best = (km, i, j)
    return best


def _same_kind(u, v):
    """Neither is a private facility against a public one, or another kind of unit."""
    if {u.sector, v.sector} == {"GOVERNMENT", "PRIVATE"}:
        return False
    return "MIXED" not in (u.sector, v.sector) and u.kinds == v.kinds


def _compatible(u, v):
    if u.sources & v.sources:
        return False  # the source lists them as two, or v2 would have joined them
    return _same_kind(u, v)


class _Groups:
    """Units merged so far in one block, with the sources each merged group holds."""

    def __init__(self, units):
        self.parent = list(range(len(units)))
        self.sources = [set(u.sources) for u in units]

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def join(self, a, b, same_source=False):
        """Merge the groups of a and b unless they hold a source in common."""
        a, b = self.find(a), self.find(b)
        if a == b or (not same_source and self.sources[a] & self.sources[b]):
            return False
        self.parent[b] = a
        self.sources[a] |= self.sources[b]
        return True


# --------------------------------------------------------------------- R14
def _match_same_source(units, groups):
    """One source listing one facility twice: the same name, within 3 km.

    The same name in full, not only the same place: every word that is not a
    facility word has to agree, because a source that writes 'Puri' and
    'I.D.H, Puri', or 'Ranip' and 'New Ranip', is listing two facilities.

    Twice, not more. A name one source gives to three or more facilities of a
    district is a label they share ('Surat Municipal Commission', 39 urban PHCs),
    and joining those by distance would chain a city's PHCs into one.
    """
    by_name = {}
    for k, u in enumerate(units):
        for name, rec, des in u.names:
            by_name.setdefault(name.replace(" ", ""), []).append((k, rec, des))
    out = []
    for listed in by_name.values():
        holders = {}
        for k, _, _ in listed:
            for source in units[k].sources:
                holders.setdefault(source, set()).add(k)
        for x in range(len(listed)):
            for y in range(x + 1, len(listed)):
                (ua, ra, desa), (ub, rb, desb) = listed[x], listed[y]
                u, v = units[ua], units[ub]
                shared = u.sources & v.sources
                if ua == ub or not any(len(holders[s]) == 2 for s in shared):
                    continue
                if not _same_kind(u, v) or desa != desb:
                    continue  # the source wrote the two rows differently
                km = _distance(u, v)[0]
                if np.isfinite(km) and km <= D_SPELLING:
                    if groups.join(ua, ub, same_source=True):
                        out.append((ra, rb, 100.0, km, "R14_PUBLIC_SAME_SOURCE"))
    return out


# ------------------------------------------------------------- R11 and R12
def _name_candidates(units):
    """Every pair of units in the block whose names are alike, best name pair each."""
    entries = [(n, k, rec, des) for k, u in enumerate(units) for n, rec, des in u.names]
    if len(entries) < 2:
        return {}
    joined = [e[0].replace(" ", "") for e in entries]
    screen = process.cdist(
        joined, joined, scorer=fuzz.ratio, score_cutoff=S_PREFILTER, workers=1
    )
    sims = {}
    for a, b in zip(*np.nonzero(np.triu(screen, k=1))):
        (na, ua, ra, desa), (nb, ub, rb, desb) = entries[a], entries[b]
        if ua == ub or not _compatible(units[ua], units[ub]):
            continue
        if not _same_designators(desa, desb):
            continue
        s = name_similarity(na, nb)
        if s < S_SPELLING:
            continue
        pair = (min(ua, ub), max(ua, ub))
        if pair not in sims or s > sims[pair][0]:
            long = min(len(joined[a]), len(joined[b])) >= LONG_NAME
            sims[pair] = (s, ra, rb, long) if ua < ub else (s, rb, ra, long)
    return sims


def _name_rule(sim, long, km):
    near = np.isfinite(km)
    if sim == 100:
        return "R11_PUBLIC_NAME" if not near or km <= D_NAME else ""
    if near and km <= D_SPELLING:
        return "R12_PUBLIC_SPELLING"
    if sim >= S_SPELLING_ALONE and long and (not near or km <= D_NAME):
        return "R12_PUBLIC_SPELLING"
    return ""


def _match_names(units, groups):
    sims = _name_candidates(units)
    if not sims:
        return []
    dist = {pair: _distance(units[pair[0]], units[pair[1]]) for pair in sims}
    # Who else resembles each unit. A rival is a second candidate from a source the
    # first candidate also comes from: the source lists that name twice.
    alike = {}
    for (u, v), (s, *_) in sims.items():
        alike.setdefault(u, []).append((v, s))
        alike.setdefault(v, []).append((u, s))

    def unrivalled(u, v, s, km):
        for w, sw in alike[u]:
            if (
                w == v
                or sw < s - RIVAL_MARGIN
                or not (units[w].sources & units[v].sources)
            ):
                continue
            if groups.find(w) == groups.find(v):
                continue  # the same facility, listed twice by that source
            if not (np.isfinite(km) and km <= D_SPELLING):
                return False  # location has to choose, and here it cannot
            other = dist[(min(u, w), max(u, w))][0]
            # A rival with no usable point cannot be shown to be nearer, and two
            # facilities of one name do not both lie within 3 km.
            if np.isfinite(other) and other < NEAREST_MARGIN * km:
                return False
        return True

    ranked = sorted(
        sims.items(),
        key=lambda kv: (
            -kv[1][0],
            dist[kv[0]][0] if np.isfinite(dist[kv[0]][0]) else 1e9,
        ),
    )
    out = []
    for (u, v), (s, ru, rv, long) in ranked:
        km = dist[(u, v)][0]
        rule = _name_rule(s, long, km)
        if not rule or not unrivalled(u, v, s, km) or not unrivalled(v, u, s, km):
            continue
        if groups.join(u, v):
            out.append((ru, rv, s, km, rule))
    return out


# --------------------------------------------------------------------- R13
def _match_nearest(units, groups):
    """A group with no place name joins the group nearest to it, if that is clear."""
    members = {}
    for k in range(len(units)):
        members.setdefault(groups.find(k), []).append(k)
    roots = [r for r, ks in members.items() if any(units[k].points for k in ks)]
    if len(roots) < 2:
        return []
    points = {r: [p for k in members[r] for p in units[k].points] for r in roots}
    nameless = {r: not any(units[k].names for k in members[r]) for r in roots}
    sector, kind = {}, {}
    for r in roots:
        found = {units[k].sector for k in members[r]} - {None}
        sector[r] = found.pop() if len(found) == 1 else ("MIXED" if found else None)
        kind[r] = (
            frozenset().union(*(units[k].kinds for k in members[r])),
            frozenset().union(*(units[k].other for k in members[r])),
        )
    if not any(nameless.values()):
        return []

    flat = [(la, lo, rec, r) for r in roots for la, lo, rec in points[r]]
    la = np.array([p[0] for p in flat])
    lo = np.array([p[1] for p in flat])
    owner = np.array([roots.index(p[3]) for p in flat])
    D = R.haversine(la[:, None], lo[:, None], la[None, :], lo[None, :])
    n = len(roots)
    G = np.full((n, n), np.inf)  # closest approach of each pair of groups
    arg = {}
    for a in range(n):
        ia = np.flatnonzero(owner == a)
        for b in range(a + 1, n):
            if groups.sources[roots[a]] & groups.sources[roots[b]]:
                continue
            if {sector[roots[a]], sector[roots[b]]} == {"GOVERNMENT", "PRIVATE"}:
                continue
            if "MIXED" in (sector[roots[a]], sector[roots[b]]):
                continue
            if kind[roots[a]] != kind[roots[b]]:
                continue
            ib = np.flatnonzero(owner == b)
            sub = D[np.ix_(ia, ib)]
            x, y = np.unravel_index(np.argmin(sub), sub.shape)
            G[a, b] = G[b, a] = sub[x, y]
            arg[(a, b)] = (flat[ia[x]][2], flat[ib[y]][2])

    def clear_nearest(a):
        """a's nearest compatible group, if the runner-up is far enough behind."""
        row = np.sort(G[a])
        if not np.isfinite(row[0]) or row[0] > D_NEAREST:
            return None
        if len(row) > 1 and row[1] < NEAREST_MARGIN * row[0]:
            return None
        return int(np.argmin(G[a]))

    found = []
    for a in range(n):
        if not nameless[roots[a]]:
            continue
        b = clear_nearest(a)
        if b is not None and clear_nearest(b) == a:
            found.append((G[a, b], a, b))
    out = []
    for km, a, b in sorted(found):
        if groups.join(roots[a], roots[b]):
            ra, rb = arg[(a, b)] if a < b else arg[(b, a)][::-1]
            out.append((ra, rb, 0.0, float(km), "R13_PUBLIC_NEAREST"))
    return out


# ------------------------------------------------------------------ the pass
def match(d, cluster_id):
    """Pairs of records that join two v2 facilities into one.

    `d` is the record frame the v2 rules were scored on, with `village_raw`;
    `cluster_id` is the facility each record went to. The result has the columns
    of resolve.score_pairs, so it can be appended to the pairs v2 accepted and
    clustered again.
    """
    key = _district_key(d)
    blocks = _units(d, cluster_id, key, outside_district(d, key))
    found = []
    for units in blocks.values():
        if len(units) < 2:
            continue
        groups = _Groups(units)
        found += _match_same_source(units, groups)
        found += _match_names(units, groups)
        found += _match_nearest(units, groups)
    out = pd.DataFrame(found, columns=["i", "j", "name_sim", "dist_km", "match_rule"])
    out["same_state"] = True
    out["same_district"] = True
    # Not used to decide anything here; recorded so the pairs can be audited.
    for flag, column in (("same_pincode", "pincode_key"), ("same_phone", "phone_key")):
        if column in d.columns and len(out):
            a = d[column].values[out["i"].values.astype(int)]
            b = d[column].values[out["j"].values.astype(int)]
            out[flag] = pd.notna(a) & (a == b)
        else:
            out[flag] = False
    out["generic_name"] = out["match_rule"] == "R13_PUBLIC_NEAREST"
    out["type_veto"] = False
    return out.astype({"i": int, "j": int, "name_sim": float, "dist_km": float})[
        COLUMNS
    ]


# ------------------------------------------------------------------ positions
def facility_positions(d):
    """One latitude and longitude per facility.

    v2 took the median of a facility's trusted points. That is right when they
    are 100 m apart and wrong when they are 5 km apart: the midpoint of two
    reports is a place nobody reported. So where the points disagree the
    facility takes one of them: a point inside its district before one outside,
    then the point closest to the others, then the more reliable source.
    """
    lat, lon = d["latitude"].astype(float), d["longitude"].astype(float)
    uid = d["facility_uid"]
    trusted = d["geo_trust"].fillna(False).astype(bool) & lat.notna() & lon.notna()
    pos = (
        d[trusted]
        .groupby("facility_uid")[["latitude", "longitude"]]
        .median()
        .reindex(uid.unique())
        .fillna(d.groupby("facility_uid")[["latitude", "longitude"]].median())
    )
    t = pd.DataFrame(
        {
            "uid": uid[trusted].values,
            "lat": lat[trusted].values,
            "lon": lon[trusted].values,
            "outside": outside_district(d)[trusted.values],
            "rank": d.loc[trusted, "source_dataset"]
            .map({s: k for k, s in enumerate(GEO_RELIABILITY)})
            .fillna(len(GEO_RELIABILITY))
            .values,
        }
    )
    t = t[t.groupby("uid")["uid"].transform("size") > 1]
    centre = pos.loc[t["uid"].values]
    t["off"] = R.haversine(
        t["lat"].values,
        t["lon"].values,
        centre["latitude"].values,
        centre["longitude"].values,
    )
    apart = t[t.groupby("uid")["off"].transform("max") > D_AGREE]
    for fuid, g in apart.groupby("uid", sort=False):
        if not g["outside"].all():
            g = g[~g["outside"]]
        la, lo = g["lat"].values, g["lon"].values
        mid_la, mid_lo = np.median(la), np.median(lo)
        if (R.haversine(la, lo, mid_la, mid_lo) <= D_AGREE).all():
            pos.loc[fuid] = [mid_la, mid_lo]
            continue
        total = R.haversine(la[:, None], lo[:, None], la[None, :], lo[None, :]).sum(1)
        best = np.lexsort((g["rank"].values, np.round(total, 6)))[0]
        pos.loc[fuid] = [la[best], lo[best]]
    return pos
