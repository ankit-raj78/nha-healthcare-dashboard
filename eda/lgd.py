#!/usr/bin/env python
"""
District harmonization against the Local Government Directory (Gap 2).

v1 clustered district spellings against each other, which cannot see a rename:
GURGAON and GURUGRAM are different strings by any measure. This module resolves
every record to an LGD district code instead, using in order:

  name_exact    the spelling equals an LGD district of the same state
  name_fuzzy    a guarded near-match inside the same state
  source_code   NHA ships an LGD district code on every row
  alias         a reviewed rename or spelling (reference/district_aliases.csv)
  alias_parent  a district LGD no longer lists, sent to its principal parent
  alias_split   a district since split: the nearer of its named successors
  alias_nha     a spelling NHA has already tied to a code (this is how renames
                reach the older sources: NHA says KARIMGANJ is Sribhumi)
  geo_string    an unmatched spelling whose facilities all sit in one district
  geo_record    an unmatched spelling spread over several: each record goes to
                the nearest district
  unresolved    none of the above; the original spelling is kept

Why a hand-kept alias file when geography could propose the answer: it was
tried, and it is wrong in two ways that look plausible. A district with no
resolved facilities yet attracts nothing, so all of OSMANABAD went to Latur
and Beed instead of Dharashiv. And a large district loses its edges to its
neighbours, so a quarter of AHMADNAGAR went to Nashik. Every alias target is
checked against LGD at load, so a typo fails loudly instead of resolving nowhere.

There are no boundary polygons in this project. "Sits in" means "is nearest to
the median position of the facilities already resolved to that district, and
within that district's own spread". That is a proxy, it is only used for the few
per cent of records the names cannot settle, and every use is stamped in
district_method so it can be found and overruled.

NHA's codes are not taken on faith. Some NHA rows are filed under the wrong
state (51 of the 52 'Goa' rows are in Maharashtra, Telangana, Rajasthan and
Karnataka) and the code was then forced to a district of that wrong state. The
row's original district name survives in the source file, so a code is only
overturned when two independent things disagree with it: the original name is
nothing like the coded district, AND the coordinates are nowhere near it.
"""

import os
import re
from collections import Counter

import numpy as np
import pandas as pd
from rapidfuzz import fuzz

import homogenize as H

_HERE = os.path.dirname(os.path.abspath(__file__))
LGD_CSV = os.path.join(_HERE, "reference", "lgd_districts.csv")
ALIAS_CSV = os.path.join(_HERE, "reference", "district_aliases.csv")

# Our state vocabulary (build_v0.STATE_FIX) -> LGD's spelling of the same state.
STATE_ALIAS = {
    "NCT OF DELHI": "DELHI",
    "DADRA AND NAGAR HAVELI AND DAMAN AND DIU": "THE DADRA AND NAGAR HAVELI AND DAMAN AND DIU",
}
_STATE_UNALIAS = {v: k for k, v in STATE_ALIAS.items()}

FUZZY_MIN = 88  # BULDANA/BULDHANA is 93; KORIYA/KOREA is 73 and is left to geography
FUZZY_MARGIN = 3  # the best candidate must clearly beat the runner-up
MISMATCH_SIM = 60  # below this the original name is "nothing like" the coded district
ALIAS_MIN_N = 3
ALIAS_MIN_SHARE = 0.90
MIN_ANCHORS = 3  # facilities needed before a district has a usable position
MIN_REACH_KM = 40.0  # a district's reach is never taken to be smaller than this
GEO_STRING_SHARE = 0.85
NAMED_REACH_KM = (
    150.0  # how far a row may sit from the district its own source name gives
)
# District values that are a missing value written out, not a spelling of anything.
_PLACEHOLDER = {
    "",
    "NA",
    "NAN",
    "N",
    "NONE",
    "NULL",
    "UNKNOWN",
    "NOTFOUND",
    "NOTAVAILABLE",
}

_WS = re.compile(r"\s+")
_NON_ALNUM = re.compile(r"[^A-Z0-9 ]")


def _key(s):
    if s is None or s != s:
        return ""
    return _WS.sub(" ", _NON_ALNUM.sub(" ", str(s).upper())).strip()


def _squash(s):
    """Spelling with spacing and the word DISTRICT removed: BANAS KANTHA == BANASKANTHA."""
    return H._district_stem(_key(s)).replace(" ", "")


def prepare_lgd(df):
    lgd = df.copy()
    lgd["state_code"] = lgd["state_code"].astype(int)
    lgd["district_code"] = lgd["district_code"].astype(int)
    lgd["state_key"] = lgd["state_name"].map(_key)
    lgd["district_key"] = lgd["district_name"].map(_key)
    lgd["district_sq"] = lgd["district_name"].map(_squash)
    return lgd


def load_lgd(path=LGD_CSV):
    return prepare_lgd(pd.read_csv(path, dtype=str, keep_default_na=False))


def prepare_aliases(df, lgd):
    """{(state_norm, squashed spelling): (kind, [lgd district codes])}, validated."""
    known = {
        (sk, sq): code
        for sk, sq, code in zip(
            lgd["state_key"], lgd["district_sq"], lgd["district_code"]
        )
    }
    out, bad = {}, []
    for state, spelling, kind, targets in zip(
        df["state_norm"], df["spelling"], df["kind"], df["targets"]
    ):
        if kind not in ("rename", "parent", "split"):
            bad.append(f"{state}/{spelling}: unknown kind {kind!r}")
        codes = []
        for t in str(targets).split("|"):
            code = known.get((STATE_ALIAS.get(state, state), _squash(t)))
            if code is None:
                bad.append(f"{state}/{spelling} -> {t.strip()}")
            else:
                codes.append(code)
        out[(state, _squash(spelling))] = (kind, codes)
    if bad:
        raise ValueError(
            "district aliases that do not name an LGD district of that state: "
            + "; ".join(bad)
        )
    return out


def load_aliases(lgd, path=ALIAS_CSV):
    return prepare_aliases(pd.read_csv(path, dtype=str, keep_default_na=False), lgd)


def _haversine(lat1, lon1, lat2, lon2):
    p = np.pi / 180.0
    a = (
        np.sin((lat2 - lat1) * p / 2) ** 2
        + np.cos(lat1 * p) * np.cos(lat2 * p) * np.sin((lon2 - lon1) * p / 2) ** 2
    )
    return 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


class _Index:
    def __init__(self, lgd):
        self.by_state = {
            s: list(zip(g["district_code"], g["district_key"], g["district_sq"]))
            for s, g in lgd.groupby("state_key")
        }
        self.by_sq = {}
        for code, sq in zip(lgd["district_code"], lgd["district_sq"]):
            self.by_sq.setdefault(sq, []).append(code)
        self.all = list(
            zip(lgd["district_code"], lgd["district_key"], lgd["district_sq"])
        )
        self.sq_of = dict(zip(lgd["district_code"], lgd["district_sq"]))
        self.label_of = dict(zip(lgd["district_code"], lgd["district_key"]))
        self.state_code_of = dict(zip(lgd["district_code"], lgd["state_code"]))
        self.state_key_of = dict(zip(lgd["district_code"], lgd["state_key"]))
        self.code_of_state = dict(zip(lgd["state_key"], lgd["state_code"]))


def _fuzzy(district_norm, candidates):
    """Best guarded near-match among (code, key, squash) candidates, or None."""
    stem, sq = H._district_stem(_key(district_norm)), _squash(district_norm)
    scored = sorted(
        (
            (fuzz.ratio(sq, csq), code)
            for code, ckey, csq in candidates
            if H._district_guard(stem, H._district_stem(ckey))
        ),
        reverse=True,
    )
    if not scored or scored[0][0] < FUZZY_MIN:
        return None
    if len(scored) > 1 and scored[0][0] - scored[1][0] < FUZZY_MARGIN:
        return None
    return scored[0][1]


def _match_name(state_norm, district_norm, idx, aliases):
    """(code, method) for one spelling. A split alias returns ("split", [codes])
    and is settled later, once the successors have positions."""
    sq = _squash(district_norm)
    cands = idx.by_state.get(STATE_ALIAS.get(state_norm, state_norm))
    if not cands or sq in _PLACEHOLDER:
        return None, "unresolved"
    for code, _, csq in cands:
        if csq == sq:
            return code, "name_exact"
    # A reviewed alias outranks a fuzzy match: it is knowledge, the other is a guess.
    kind, codes = aliases.get((state_norm, sq), (None, None))
    if kind == "split":
        return "split", codes
    if kind:
        return codes[0], "alias" if kind == "rename" else "alias_parent"
    code = _fuzzy(district_norm, cands)
    return (code, "name_fuzzy") if code is not None else (None, "unresolved")


def _centres(code, lat, lon, usable):
    """Median position and reach (95th-percentile spread) of each district's facilities."""
    f = pd.DataFrame({"code": code, "lat": lat, "lon": lon})[usable & pd.notna(code)]
    out = {}
    for c, g in f.groupby("code"):
        if len(g) < MIN_ANCHORS:
            continue
        clat, clon = g["lat"].median(), g["lon"].median()
        spread = _haversine(g["lat"].values, g["lon"].values, clat, clon)
        out[int(c)] = (
            clat,
            clon,
            max(MIN_REACH_KM, 2 * float(np.percentile(spread, 95))),
        )
    return out


def _nearest(lat, lon, codes, centres, min_reach=0.0):
    """(code, km) of the nearest district among `codes` that reaches this point."""
    best = (None, np.inf)
    for c in codes:
        if c not in centres:
            continue
        clat, clon, reach = centres[c]
        km = float(_haversine(lat, lon, clat, clon))
        if km <= max(reach, min_reach) and km < best[1]:
            best = (c, km)
    return best


def resolve_districts(d, lgd, aliases=None):
    """Resolve every record to an LGD district.

    `d` needs: source_dataset, state_norm, district_norm, latitude, longitude,
    geo_trust, src_lgd_district_code, district_orig_raw (the last two are NHA's).

    Returns (per-record frame aligned to d.index, dim_district audit table).
    """
    idx = _Index(lgd)
    aliases = aliases or {}
    n = len(d)
    state_in = d["state_norm"].astype(object).values
    dist_in = d["district_norm"].astype(object).values
    lat = pd.to_numeric(d["latitude"], errors="coerce").values
    lon = pd.to_numeric(d["longitude"], errors="coerce").values
    usable = (
        d["geo_trust"].fillna(False).astype(bool).values
        & np.isfinite(lat)
        & np.isfinite(lon)
    )

    code = np.full(n, np.nan)
    method = np.full(n, "unresolved", dtype=object)
    state_out = state_in.copy()
    successors = {}  # record -> candidate codes, for split districts

    # 1. Names and reviewed aliases, once per distinct (state, spelling).
    lut = {}
    for s, dn in set(zip(state_in, dist_in)):
        lut[(s, dn)] = (
            _match_name(s, dn, idx, aliases)
            if isinstance(s, str) and isinstance(dn, str)
            else (None, "unresolved")
        )
    for i, k in enumerate(zip(state_in, dist_in)):
        c, m = lut[k]
        if isinstance(c, str):  # the "split" marker
            successors[i] = m
        elif c is not None:
            code[i], method[i] = c, m

    # 2. NHA's own code outranks the name: it is what carries a renamed district.
    src = pd.to_numeric(d["src_lgd_district_code"], errors="coerce").values
    has_src = np.isfinite(src) & np.isin(src, list(idx.sq_of))
    orig_sq = np.array(
        [_squash(v) for v in d["district_orig_raw"].values], dtype=object
    )
    mismatch = np.zeros(n, dtype=bool)
    sim_cache = {}
    for i in np.flatnonzero(has_src):
        if not orig_sq[i]:
            continue
        k = (orig_sq[i], int(src[i]))
        if k not in sim_cache:
            sim_cache[k] = fuzz.ratio(k[0], idx.sq_of[k[1]])
        mismatch[i] = sim_cache[k] < MISMATCH_SIM
    take = has_src & ~mismatch
    code[take], method[take] = src[take], "source_code"
    for i in np.flatnonzero(has_src):
        successors.pop(i, None)

    centres = _centres(code, lat, lon, usable & ~mismatch)

    # 3. NHA rows whose original district name is nothing like their coded district.
    # Most are renames and keep their code; the rest were filed under the wrong state.
    for i in np.flatnonzero(has_src & mismatch):
        coded = int(src[i])
        named_elsewhere = [c for c in idx.by_sq.get(orig_sq[i], []) if c != coded]
        if not usable[i]:
            # No coordinates to arbitrate. A name that belongs to another district
            # is a real conflict; anything else is most likely a rename.
            if named_elsewhere:
                code[i], method[i] = np.nan, "conflict_unresolved"
            else:
                code[i], method[i] = coded, "source_code"
            continue
        if (
            coded not in centres
            or _nearest(lat[i], lon[i], [coded], centres)[0] is not None
        ):
            code[i], method[i] = coded, "source_code"  # it sits where the code says
            continue
        named = named_elsewhere or [
            c
            for c in [_fuzzy(d["district_orig_raw"].values[i], idx.all)]
            if c is not None and c != coded
        ]
        # The row's own district name is testimony, so it is believed further out
        # than a district's usual reach before a stranger district is considered.
        c, _ = _nearest(lat[i], lon[i], named, centres, min_reach=NAMED_REACH_KM)
        how = "repaired_from_source_name"
        if c is None:
            c, _ = _nearest(lat[i], lon[i], list(centres), centres)
            how = "repaired_by_location"
        if c is None:
            code[i], method[i] = np.nan, "conflict_unresolved"
        else:
            code[i], method[i] = c, how
            sk = idx.state_key_of[c]
            state_out[i] = _STATE_UNALIAS.get(sk, sk)

    # 4. Spellings NHA has tied to a code, for the sources that have none. Learned
    # after step 3 on purpose: a rename (KARIMGANJ, coded Sribhumi) looks like a
    # mismatch until step 3 clears it, and renames are what this step is for.
    votes = {}
    for i in np.flatnonzero(has_src & (method == "source_code")):
        for sq in {_squash(dist_in[i]), orig_sq[i]}:
            if sq:
                votes.setdefault((state_in[i], sq), Counter())[int(src[i])] += 1
    learned = {}
    for k, cnt in votes.items():
        top, top_n = cnt.most_common(1)[0]
        if top_n >= ALIAS_MIN_N and top_n / sum(cnt.values()) >= ALIAS_MIN_SHARE:
            learned[k] = top
    for i in np.flatnonzero(np.isnan(code) & (method == "unresolved")):
        if i in successors:
            continue
        c = learned.get((state_in[i], _squash(dist_in[i])))
        if c is not None:
            code[i], method[i] = c, "alias_nha"

    centres = _centres(code, lat, lon, usable)

    # 5. Split districts: the nearer of the named successors, whatever the distance,
    # because the facility is certainly in one of them.
    for i, cands in successors.items():
        placed = [c for c in cands if c in centres]
        if usable[i] and placed:
            km = [
                float(_haversine(lat[i], lon[i], centres[c][0], centres[c][1]))
                for c in placed
            ]
            code[i], method[i] = placed[int(np.argmin(km))], "alias_split"
        else:
            code[i], method[i] = cands[0], "alias_split_default"

    # 6. Geography, last, for the spellings nothing above could place.
    todo = pd.DataFrame(
        {"i": np.flatnonzero(np.isnan(code) & (method == "unresolved"))}
    )
    todo["state"], todo["dn"] = state_in[todo["i"].values], dist_in[todo["i"].values]
    todo = todo[
        np.array(
            [
                isinstance(s, str) and isinstance(x, str)
                for s, x in zip(todo["state"], todo["dn"])
            ],
            dtype=bool,
        )
    ]
    for (s, dn), g in todo.groupby(["state", "dn"], sort=False):
        in_state = [c for c, _, _ in idx.by_state.get(STATE_ALIAS.get(s, s), [])]
        placed = {}
        for i in g["i"].values:
            if usable[i]:
                c, _ = _nearest(lat[i], lon[i], in_state, centres)
                if c is not None:
                    placed[i] = c
        if not placed:
            continue
        top, top_n = Counter(placed.values()).most_common(1)[0]
        whole_string = (
            _squash(dn) not in _PLACEHOLDER
            and len(placed) >= MIN_ANCHORS
            and top_n / len(placed) >= GEO_STRING_SHARE
        )
        if whole_string:
            code[g["i"].values], method[g["i"].values] = top, "geo_string"
        else:
            for i, c in placed.items():
                code[i], method[i] = c, "geo_record"

    resolved = np.isfinite(code)
    icode = np.where(resolved, code, -1).astype(int)
    district = np.array(
        [
            idx.label_of[c] if ok else (dn if isinstance(dn, str) else None)
            for c, ok, dn in zip(icode, resolved, dist_in)
        ],
        dtype=object,
    )
    state_code = np.array(
        [
            (
                idx.state_code_of[c]
                if ok
                else idx.code_of_state.get(STATE_ALIAS.get(s, s), np.nan)
            )
            for c, ok, s in zip(icode, resolved, state_out)
        ],
        dtype=float,
    )
    out = pd.DataFrame(
        {
            "state_norm": state_out,
            "district_norm": dist_in,
            "lgd_state_code": pd.array(state_code, dtype="Float64").astype("Int64"),
            "lgd_district_code": pd.array(code, dtype="Float64").astype("Int64"),
            "district": district,
            "district_method": method,
            "state_repaired": state_out != state_in,
        },
        index=d.index,
    )
    out["state_repaired"] = out["state_repaired"] & pd.notna(out["state_norm"])

    dim = (
        pd.DataFrame(
            {
                "state_norm": state_in,
                "district_norm": dist_in,
                "district_method": method,
                "lgd_district_code": out["lgd_district_code"].values,
                "district": district,
                "state_resolved": state_out,
            }
        )
        .groupby(
            [
                "state_norm",
                "district_norm",
                "district_method",
                "lgd_district_code",
                "district",
                "state_resolved",
            ],
            dropna=False,
        )
        .size()
        .reset_index(name="n_records")
        .sort_values("n_records", ascending=False)
        .reset_index(drop=True)
    )
    return out, dim
