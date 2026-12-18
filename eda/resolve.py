#!/usr/bin/env python
"""
Phase 3 — cross-source entity resolution.

Turns 341,720 source records into one row per *real-world facility*, so that
`count(*)` stops being an upper bound (Gap 4).

Design, and why:

  Blocking is geo-primary.  Names are unusable on a large fraction of rows: 32,336
  records have a name that is nothing but its own facility type ('PRIMARY HEALTH
  CENTRE'), and 93 distinct facilities in Nanded district share that string. Any
  name+district matcher merges them into one. So geography proposes, name
  disposes.

  Matching is rule-based, not a single score threshold.  Every merge is stamped
  with the rule that caused it, so a wrong cluster can be traced to a rule and the
  rule can be changed. A tuned scalar score cannot be audited that way.

  Every rule is conservative by construction.  A false merge destroys a facility
  and is invisible in the output; a missed merge leaves the count too high and is
  visible as a duplicate. Given no labeled data, we take the visible error.

Precision/recall are NOT claimed here. eda/er_review_sample.csv is emitted for
hand-labeling; until that is labeled, the match rates below are unvalidated and
must be reported as such.
"""

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process

# ------------------------------------------------------------------ parameters
GEO_CELL = 0.01  # ~1.1 km blocking grid
MAX_BLOCK = 400  # blocks larger than this are split; leftovers reported
R_EARTH_KM = 6371.0

# Rule thresholds. Named so the report can quote them.
D_SAME_POINT = 0.05  # km — effectively the same coordinate
D_CLOSE = 0.50  # km
D_NEAR = 1.50  # km
D_GENERIC = 0.15  # km — the only distance at which a nameless row may merge
D_PHONE = 25.0  # km — a shared phone across more than this is a call centre
S_LOW, S_WEAK, S_NAME, S_STRONG, S_EXACT = 70, 60, 85, 92, 95

# v2. A coordinate shared by many records is distrusted as a district centroid,
# but the same test also distrusts a hospital that one source registered five
# times at its real location. What tells the two apart is how many different
# names share the point.
NAME_CELL = 0.001  # ~110 m blocking cell for the identical-name pass
MAX_POINT_NAMES = 3  # more distinct names than this on one point = a stacked centroid
MAX_NAME_CELLS = (
    3  # a name found in more ~1 km cells than this is a chain or a common name
)

# v2 type compatibility. Two different known types are the same facility only in
# these cases; everywhere else a shared place name means a shared village.
_WELLNESS_OF = {"PHC", "SUB_CENTRE"}  # what a Health & Wellness Centre used to be
_HOSPITAL_AS = {
    "CHC",
    "SUB_DISTRICT_HOSPITAL",
    "DISTRICT_HOSPITAL",
    "MEDICAL_COLLEGE",
    "MATERNITY_HOME",
}  # a hospital named without its tier
_UNTYPED = ["UNKNOWN", "OTHER"]
_NARROW_CLASSES = [
    "BLOOD",
    "RETAIL",
    "DIAG",
]  # never the same thing as an untyped record


def _compatible_types(ta, tb):
    same = ta == tb
    untyped = np.isin(ta, _UNTYPED) | np.isin(tb, _UNTYPED)
    wellness = ((ta == "WELLNESS_CENTRE") & np.isin(tb, list(_WELLNESS_OF))) | (
        (tb == "WELLNESS_CENTRE") & np.isin(ta, list(_WELLNESS_OF))
    )
    hospital = ((ta == "HOSPITAL") & np.isin(tb, list(_HOSPITAL_AS))) | (
        (tb == "HOSPITAL") & np.isin(ta, list(_HOSPITAL_AS))
    )
    return same | untyped | wellness | hospital


def haversine(lat1, lon1, lat2, lon2):
    p = np.pi / 180.0
    a = (
        np.sin((lat2 - lat1) * p / 2) ** 2
        + np.cos(lat1 * p) * np.cos(lat2 * p) * np.sin((lon2 - lon1) * p / 2) ** 2
    )
    return 2 * R_EARTH_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


# ------------------------------------------------------------------- blocking
def _pairs_from_blocks(keys, mask=None, max_block=MAX_BLOCK, label=""):
    """Yield candidate index pairs from equal-key blocks.

    Blocks over `max_block` are dropped rather than silently truncated, and the
    number of rows lost is returned so the caller can report it.
    """
    idx = np.arange(len(keys))
    if mask is not None:
        idx = idx[np.asarray(mask)]
    ks = pd.Series(np.asarray(keys)[idx], index=idx).dropna()
    ks = ks[ks.astype(str) != ""]
    out, dropped_rows, dropped_blocks = [], 0, 0
    for _, grp in ks.groupby(ks.values, sort=False):
        members = grp.index.values
        if len(members) < 2:
            continue
        if len(members) > max_block:
            dropped_rows += len(members)
            dropped_blocks += 1
            continue
        i, j = np.triu_indices(len(members), k=1)
        out.append(np.column_stack([members[i], members[j]]))
    pairs = np.vstack(out) if out else np.empty((0, 2), dtype=int)
    return pairs, {
        "block_pass": label,
        "oversized_blocks": dropped_blocks,
        "rows_in_oversized_blocks": dropped_rows,
        "pairs": len(pairs),
    }


def candidate_pairs(d, same_point=False):
    """Five blocking passes, unioned. Each targets a different failure of the others.

    `same_point=True` (v2) adds the passes that propose duplicates the first five
    cannot see: the geo grids skip every untrusted coordinate, and a facility
    registered several times at one coordinate is untrusted for exactly that reason.
    """
    n = len(d)
    lat, lon = d["latitude"].values, d["longitude"].values
    geo = d["geo_trust"].values.astype(bool) & np.isfinite(lat) & np.isfinite(lon)

    passes, stats = [], []

    # 1+2. Geo grid, and the same grid offset by half a cell. The offset pass is
    # what catches two records that sit 40 m apart but on opposite sides of a cell
    # boundary — a single grid silently misses those.
    for off, name in [(0.0, "geo_grid"), (GEO_CELL / 2, "geo_grid_offset")]:
        cell = np.where(
            geo,
            np.floor((lat + off) / GEO_CELL).astype("float64") * 1e6
            + np.floor((lon + off) / GEO_CELL).astype("float64"),
            np.nan,
        )
        p, s = _pairs_from_blocks(cell, mask=geo, label=name)
        passes.append(p)
        stats.append(s)

    # 3. Name + district, for the 56,090 rows whose geo cannot be trusted.
    core = d["name_core"].fillna("").values
    informative = np.array([len(c) >= 5 for c in core])
    key = pd.Series(
        np.where(
            informative,
            d["state_norm"].fillna("")
            + "|"
            + d["district_canon"].fillna("")
            + "|"
            + pd.Series(core).str[:5],
            None,
        )
    )
    p, s = _pairs_from_blocks(key.values, label="name_district")
    passes.append(p)
    stats.append(s)

    # 4. Exact dialable phone — the only high-precision identifier in the data.
    p, s = _pairs_from_blocks(d["phone_key"].values, label="phone")
    passes.append(p)
    stats.append(s)

    # 5. Pincode + name prefix, for rows with a pincode but no usable geo.
    key = np.where(
        d["pincode_key"].notna().values & informative,
        d["pincode_key"].fillna("").values + "|" + pd.Series(core).str[:4].values,
        None,
    )
    p, s = _pairs_from_blocks(key, label="pincode_name")
    passes.append(p)
    stats.append(s)

    if same_point:
        # 6+7. Identical name in the same ~110 m cell, trusted or not, with the same
        # half-cell offset trick as the geo grid.
        located = (
            d["geo_in_bbox"].fillna(False).values.astype(bool)
            & np.isfinite(lat)
            & np.isfinite(lon)
        )
        name = d["name_norm"].fillna("").values.astype(str)
        named = located & (np.char.str_len(name) > 0)
        for off, label in [
            (0.0, "same_name_point"),
            (NAME_CELL / 2, "same_name_point_offset"),
        ]:
            safe_lat, safe_lon = np.where(named, lat, 0.0), np.where(named, lon, 0.0)
            cell = (
                np.floor((safe_lat + off) / NAME_CELL).astype("int64").astype(str)
                + "|"
                + np.floor((safe_lon + off) / NAME_CELL).astype("int64").astype(str)
            )
            key = pd.Series(name).str.cat(pd.Series(cell), sep="|").values
            p, s = _pairs_from_blocks(key, mask=named, label=label)
            passes.append(p)
            stats.append(s)
        # 8. The same source listing one of its own facility ids more than once.
        sid = d["source_facility_id"]
        key = np.where(
            sid.notna().values,
            d["source_dataset"].astype(str).values
            + "|"
            + sid.fillna("").astype(str).values,
            None,
        )
        p, s = _pairs_from_blocks(key, label="same_source_id")
        passes.append(p)
        stats.append(s)

    kept = [p for p in passes if len(p)]
    if not kept:
        return np.empty((0, 2), dtype=int), pd.DataFrame(stats), n
    allp = np.unique(np.sort(np.vstack(kept), axis=1), axis=0)
    return allp, pd.DataFrame(stats), n


# -------------------------------------------------------------------- scoring
def _name_numbers(names):
    """The standalone numbers in each name, as one comparable string.

    'CIVIL DISPENSARY SECTOR 19' -> '19'. Digits inside a word ('24X7') are not
    a number. name_core drops every token of two characters or fewer, so without
    this the sector, ward and unit numbers that tell sibling facilities apart
    never reach the similarity score.
    """
    found = (
        pd.Series(names)
        .fillna("")
        .astype(str)
        .str.findall(r"(?<![A-Z0-9])\d+(?![A-Z0-9])")
    )
    return found.map(lambda x: " ".join(sorted(set(x)))).values


def score_pairs(d, pairs, same_source="veto", guards=False):
    """Score every candidate pair and apply the decision rules.

    same_source="veto" (v1): two records from one source never merge.
    same_source="identical" (v2): they may, but only on identity, never on
    similarity: a repeated source id (R0), or an identical name at the same
    point (R9, R10). The fuzzy rules R1-R8 stay closed to same-source pairs.

    guards=True (v2) closes holes found two ways: by reading v1's largest
    clusters, and by an independent review of 390 pairs. Each had merged
    facilities that are not the same:
      - numbers: the fuzzy rules refuse two names whose standalone numbers
        differ. v1 merged every 'Civil Dispensary Sector NN' in Chandigarh.
      - R5: a name with no identifying word may absorb a differently named
        neighbour only on the public ladder, where two PHCs 100 m apart do not
        happen. Off it, 'CARE HOSPITAL' swallowed eleven hospitals on one road.
      - types: a shared place name is not a shared facility. A dispensary is
        not the PHC, a clinic is not the hospital, and a wellness centre is
        never the CHC. See _compatible_types for what may still pair up.
      - sector: a government and a private facility are never the same.
      - state: two records filed under different states do not merge on a
        coordinate, which is the less reliable of the two fields.
      - a blood bank, pharmacy or lab never merges with an untyped record.
      - chains: an identical name on a stacked point needs the same address,
        not just the same pincode, when that name is found all over the country.
    """
    a, b = pairs[:, 0], pairs[:, 1]
    g = d.iloc[a].reset_index(drop=True), d.iloc[b].reset_index(drop=True)
    A, B = g

    dist = haversine(
        A["latitude"].values,
        A["longitude"].values,
        B["latitude"].values,
        B["longitude"].values,
    )
    both_geo = (
        A["geo_trust"].values.astype(bool)
        & B["geo_trust"].values.astype(bool)
        & np.isfinite(dist)
    )
    dist = np.where(both_geo, dist, np.inf)

    # Name similarity on the identifying part of the name, falling back to the
    # full name when a core is absent on either side.
    ca, cb = A["name_core"].fillna("").values, B["name_core"].fillna("").values
    na, nb = A["name_norm"].fillna("").values, B["name_norm"].fillna("").values
    use_core = (np.char.str_len(ca.astype(str)) > 0) & (
        np.char.str_len(cb.astype(str)) > 0
    )
    xa = np.where(use_core, ca, na)
    xb = np.where(use_core, cb, nb)
    # token_sort_ratio, NOT token_set_ratio: the set variant scores 100 whenever one
    # token set is a subset of the other, so a core of 'AYURVEDA' matched
    # 'AYURVEDA VECHOOCHIRA' perfectly and chained 66 distinct dispensaries into
    # one facility. Subset agreement is not identity.
    sim = _cpdist(xa, xb)

    # How much identity each side's name actually carries. Both sides must clear
    # the bar a rule asks for — the weaker name governs.
    sa, sb = A["name_strength"].values, B["name_strength"].values
    strong = (sa == "STRONG") & (sb == "STRONG")
    medium = ((sa != "WEAK") & (sb != "WEAK")) & ~strong
    generic = (sa == "WEAK") | (sb == "WEAK")

    same_state = (A["state_norm"].values == B["state_norm"].values) & A[
        "state_norm"
    ].notna().values
    same_district = (
        same_state
        & (A["district_canon"].values == B["district_canon"].values)
        & A["district_canon"].notna().values
    )
    same_pin = (A["pincode_key"].values == B["pincode_key"].values) & A[
        "pincode_key"
    ].notna().values
    same_phone = (A["phone_key"].values == B["phone_key"].values) & A[
        "phone_key"
    ].notna().values

    # Veto: different hard type classes are never the same facility. A blood bank
    # on a hospital campus shares the hospital's coordinate and must not absorb it.
    cla, clb = A["type_class"].values, B["type_class"].values
    known = pd.notna(cla) & pd.notna(clb)
    veto = known & (cla != clb)

    # Veto: different rungs of the public-health ladder. A sub-centre is built
    # next to its PHC, so 'KARAHALLI B SUBCENTER' 126 m from 'PHC KARAHALLI' is
    # two facilities, not one — and geo alone will always say otherwise.
    ta, tb = A["tier"].values, B["tier"].values
    veto |= np.isfinite(ta) & np.isfinite(tb) & (ta != tb)

    # Veto: two rows from the same source were already deduplicated within that
    # source by build_v0. Re-merging them here would silently undo that decision.
    # v0 only removes exact duplicate rows, though: NHA still lists 3,146 of its
    # own facility ids twice, and registers many hospitals several times over
    # under different ids. v2 lets those through on identity alone (below).
    same_src = A["source_dataset"].values == B["source_dataset"].values
    hard_veto = veto.copy()
    veto |= same_src
    typa, typb = A["type_canon"].values, B["type_canon"].values
    if guards:
        # These hold for the identity rules as well as the fuzzy ones.
        if "sector" in d.columns:
            seca, secb = A["sector"].values, B["sector"].values
            hard_veto |= ((seca == "GOVERNMENT") & (secb == "PRIVATE")) | (
                (seca == "PRIVATE") & (secb == "GOVERNMENT")
            )
        sta, stb = A["state_norm"].values, B["state_norm"].values
        hard_veto |= pd.notna(sta) & pd.notna(stb) & (sta != stb)
        hard_veto |= ((typa == "WELLNESS_CENTRE") & np.isfinite(tb) & (tb >= 3)) | (
            (typb == "WELLNESS_CENTRE") & np.isfinite(ta) & (ta >= 3)
        )
        narrow_a, narrow_b = np.isin(cla, _NARROW_CLASSES), np.isin(
            clb, _NARROW_CLASSES
        )
        hard_veto |= (narrow_a | narrow_b) & ~(
            pd.Series(cla).fillna("").values == pd.Series(clb).fillna("").values
        )
        veto |= hard_veto
        nums = _name_numbers(d["name_norm"].values)
        veto |= nums[a] != nums[b]
    type_compat = (
        _compatible_types(typa, typb) if guards else np.ones(len(pairs), dtype=bool)
    )

    rule = np.full(len(pairs), "", dtype=object)

    def apply(name, cond, blocked=None):
        free = (rule == "") & ~(veto if blocked is None else blocked)
        rule[free & cond] = name

    identity = same_source == "identical"
    if identity:
        ida, idb = A["source_facility_id"], B["source_facility_id"]
        same_id = same_src & ida.notna().values & (ida.values == idb.values)
        # The source's own identifier outranks every veto: it is one registration.
        apply("R0_SAME_ID", same_id, blocked=np.zeros(len(pairs), dtype=bool))

    # Order matters: the most specific evidence claims the pair first. Every rule
    # pairs a distance budget with a name-strength requirement — the further apart
    # two records are, the more the name has to carry.
    # A shared phone is strong evidence only nearby: a district health office
    # number appears against every CHC in the district, which merged two CHCs
    # 90 km apart in the first build.
    apply(
        "R1_PHONE",
        same_phone & (sim >= S_WEAK) & same_state & (~both_geo | (dist <= D_PHONE)),
    )
    apply(
        "R2_SAME_POINT",
        (dist <= D_SAME_POINT) & (sim >= S_LOW) & ~generic & type_compat,
    )
    apply("R3_GEO_NAME", (dist <= D_CLOSE) & (sim >= S_NAME) & strong & type_compat)
    apply("R4_GEO_LOOSE", (dist <= D_NEAR) & (sim >= S_EXACT) & strong & type_compat)
    # A row whose name identifies nothing may only merge on a near-identical
    # coordinate, and only when the type agrees exactly.
    same_type = A["type_canon"].values == B["type_canon"].values
    # v1 let any nameless row merge with any same-typed neighbour. That is sound
    # on the public ladder and nowhere else, so elsewhere the two names must
    # themselves all but agree.
    r5_ok = (
        (np.isfinite(ta) | (sim >= S_EXACT))
        if guards
        else np.ones(len(pairs), dtype=bool)
    )
    apply("R5_GEO_GENERIC", (dist <= D_GENERIC) & generic & same_type & r5_ok)
    # One weak-but-present name (a single short token like 'CHITTAR'): treat it as
    # corroboration of a coincident point, never as evidence at distance.
    apply("R6_GEO_MEDIUM", (dist <= D_GENERIC) & medium & (sim >= S_NAME) & type_compat)
    # No usable geo on at least one side: demand an almost-exact, long, specific
    # name inside one district.
    # The core drops type words, so 'X CLINIC' and 'X HOSPITAL' score 100. With no
    # coordinates to separate them the types have to be compatible.
    apply(
        "R7_NAME_DIST",
        ~both_geo
        & same_district
        & (sim >= S_EXACT)
        & strong
        & type_compat
        & (np.char.str_len(ca.astype(str)) >= 10),
    )
    apply("R8_PIN_NAME", ~both_geo & same_pin & (sim >= S_EXACT) & strong & type_compat)

    if identity:
        # Distance between the raw coordinates, trusted or not. An untrusted point
        # is still a point; what it cannot do is vouch for a *different* name.
        located = A["geo_in_bbox"].fillna(False).values.astype(bool) & B[
            "geo_in_bbox"
        ].fillna(False).values.astype(bool)
        raw = haversine(
            A["latitude"].values,
            A["longitude"].values,
            B["latitude"].values,
            B["longitude"].values,
        )
        raw = np.where(located & np.isfinite(raw), raw, np.inf)
        identical = (na == nb) & (np.char.str_len(na.astype(str)) > 0)
        here = identical & (raw <= D_SAME_POINT) & same_type & same_district
        few_names = (A["point_names"].values <= MAX_POINT_NAMES) & (
            B["point_names"].values <= MAX_POINT_NAMES
        )
        # On a stacked centroid even a strong name repeats: two SHIVA SHAKTI MEDICAL
        # AND GENERAL STORES in different towns of one district, both geocoded to
        # the district centre. There the pincode has to agree as well.
        # ...and where the name is a chain's, found in dozens of towns, a shared
        # pincode is not enough either: two outlets of one pharmacy chain share it.
        pin_ok = same_pin
        same_addr = np.zeros(len(pairs), dtype=bool)
        if guards and "name_cells" in d.columns:
            chain = (A["name_cells"].values > MAX_NAME_CELLS) | (
                B["name_cells"].values > MAX_NAME_CELLS
            )
            pin_ok = same_pin & ~chain
            ka, kb = A["address_key"].values, B["address_key"].values
            same_addr = pd.notna(ka) & (ka == kb)
        apply(
            "R9_IDENTICAL_STRONG",
            here & strong & (few_names | pin_ok | same_addr),
            blocked=hard_veto,
        )
        # A one-word name is common enough to recur inside a district (RAMPURA),
        # so it only counts where the point is not a centroid that villages share.
        apply("R10_IDENTICAL_MEDIUM", here & medium & few_names, blocked=hard_veto)

    return pd.DataFrame(
        {
            "i": a,
            "j": b,
            "name_sim": sim,
            "dist_km": np.where(np.isfinite(dist), dist, np.nan),
            "same_state": same_state,
            "same_district": same_district,
            "same_pincode": same_pin,
            "same_phone": same_phone,
            "generic_name": generic,
            "type_veto": veto,
            "match_rule": rule,
        }
    )


def _cpdist(xa, xb):
    """Elementwise fuzzy similarity, multithreaded when the installed rapidfuzz
    supports it."""
    try:
        return np.asarray(
            process.cpdist(
                list(xa), list(xb), scorer=fuzz.token_sort_ratio, workers=-1
            ),
            dtype=float,
        )
    except AttributeError:
        return np.array(
            [fuzz.token_sort_ratio(p, q) for p, q in zip(xa, xb)], dtype=float
        )


# ----------------------------------------------------------- transitive closure
class DSU:
    def __init__(self, n):
        self.p = list(range(n))
        self.r = [0] * n

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, x, y):
        a, b = self.find(x), self.find(y)
        if a == b:
            return False
        if self.r[a] < self.r[b]:
            a, b = b, a
        self.p[b] = a
        self.r[a] += self.r[a] == self.r[b]
        return True


def cluster(n, matched):
    """Transitive closure over accepted pairs -> a cluster id per record.

    Transitivity is a real risk: A~B and B~C forces A~C even where A and C would
    never have matched directly. Cluster sizes are reported so runaway chains are
    visible rather than assumed away.
    """
    dsu = DSU(n)
    for i, j in zip(matched["i"].values, matched["j"].values):
        dsu.union(int(i), int(j))
    return np.array([dsu.find(k) for k in range(n)])


# ------------------------------------------------------------------ stable ids
def inherit_uids(cluster_id, prev_uid):
    """Carry facility ids over from the previous build.

    v1 numbered clusters by position, so any change to the clustering renumbered
    every facility after it, and anything keyed on facility_uid downstream broke.
    Here a cluster keeps a previous id when it holds the largest share of that
    id's records; where several previous facilities merge, the lowest id survives.
    Only a cluster with no claim on any previous id gets a new one.

    Returns (uid per record, crosswalk[prev_facility_uid, facility_uid, n_records]).
    """
    f = pd.DataFrame(
        {"c": np.asarray(cluster_id), "p": pd.Series(prev_uid, dtype=object).values}
    )
    known = f.dropna(subset=["p"])
    share = known.groupby(["p", "c"]).size().reset_index(name="n")
    # Each previous id goes to the cluster holding most of its records.
    owner = (
        share.sort_values(["p", "n", "c"], ascending=[True, False, True])
        .drop_duplicates("p")
        .set_index("p")["c"]
    )
    kept = (
        owner.reset_index().groupby("c")["p"].min()
    )  # lowest surviving id per cluster
    nums = [int(str(u)[1:]) for u in known["p"].unique()]
    nxt = max(nums) + 1 if nums else 1
    assigned = kept.to_dict()
    for c in pd.unique(f["c"]):
        if c not in assigned:
            assigned[c] = f"F{nxt:07d}"
            nxt += 1
    uid = f["c"].map(assigned).values
    xw = (
        pd.DataFrame({"prev_facility_uid": f["p"].values, "facility_uid": uid})
        .dropna()
        .groupby(["prev_facility_uid", "facility_uid"])
        .size()
        .reset_index(name="n_records")
    )
    return uid, xw
