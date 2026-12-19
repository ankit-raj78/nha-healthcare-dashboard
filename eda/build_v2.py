#!/usr/bin/env python
"""
Build facilities_v2: what v1 left open, closed as far as the data on hand allows.

    districts     resolved to LGD district codes (eda/lgd.py), not clustered
    states        NHA rows filed under the wrong state are moved, with evidence
    duplicates    a source may now merge with itself, on identity only
    pincode       read from the address where the source has no pincode column
    specialties   both code systems decoded to one vocabulary (eda/enrich.py)
    ownership     bare 'Private' no longer claims for-profit; public tiers filled
    facility ids  inherited from v1, so nothing keyed on facility_uid breaks

Reads db/facilities_v0.duckdb and, for the ids only, db/facilities_v1.duckdb.
Writes db/facilities_v2.duckdb. v0 and v1 are left untouched.

Run:  .venv/bin/python eda/build_v2.py
"""

import json
import os
import sys
import time

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import enrich as E  # noqa: E402
import homogenize as H  # noqa: E402
import lgd as L  # noqa: E402
import public_tier as P  # noqa: E402
import resolve as R  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DB = os.path.join(ROOT, "db", "facilities_v0.duckdb")
EDA = os.path.join(ROOT, "eda")
LABELS_CSV = os.path.join(EDA, "er_review_labels_v2.csv")

# Field-level precedence when a cluster's members disagree: most recent snapshot wins.
SOURCE_PRIORITY = {
    "CDAC_BB": 0,
    "NHA": 1,
    "PHC": 2,
    "CHC": 2,
    "CGHS": 3,
    "PMGSY": 4,
    "NHP": 5,
    "PMJAY": 6,
    "NIN": 7,
}
LARGE_CLUSTER = 8


# Each build inherits its facility ids from the one before it. v3 is this same
# pipeline with one more matching pass (eda/public_tier.py); see build_v3.py.
BUILDS = {
    "v2": {"prev": "v1", "public_tier": False},
    "v3": {"prev": "v2", "public_tier": True},
}


def build(version="v2", out_db=None, review_csv=None):
    """Run the pipeline for `version` and write its database and review sample."""
    cfg = BUILDS[version]
    before = cfg["prev"]  # the build whose facility ids this one inherits
    PREV_DB = os.path.join(ROOT, "db", f"facilities_{before}.duckdb")
    OUT_DB = out_db or os.path.join(ROOT, "db", f"facilities_{version}.duckdb")
    REVIEW_CSV = review_csv or os.path.join(EDA, f"er_review_sample_{version}.csv")

    t0 = time.time()

    def step(msg):
        print(f"[{time.time() - t0:6.1f}s] {msg}", flush=True)

    # ------------------------------------------------------------------- 1. load
    step("loading v0 …")
    con = duckdb.connect(SRC_DB, read_only=True)
    d = con.execute("""
        SELECT record_uid, source_dataset, source_facility_id,
               facility_name_raw, facility_name_norm, address_raw,
               state_norm, district_norm, block_raw, village_raw, city, pincode,
               latitude, longitude, facility_type_raw, facility_ownership_raw,
               phone, email, specialty_raw, specialty_code_system, bed_count,
               is_24x7, abdm_enabled, source_snapshot_date, geo_in_bbox, geo_trust,
               src_lgd_district_code, district_orig_raw
        FROM facility_source_record
    """).fetchdf()
    con.close()
    step(f"  {len(d):,} source records")

    # ------------------------------------------------------ 2. type and ownership
    step("homogenizing facility_type and ownership …")
    own_src = d["facility_ownership_raw"].map(E.classify_ownership)
    tc = [
        H.classify_type(t, n)
        for t, n in zip(d["facility_type_raw"], d["facility_name_raw"])
    ]
    type0 = pd.Series([x[0] for x in tc], index=d.index)
    d["type_evidence"] = [x[1] for x in tc]
    # A single-purpose registry outranks the name: a blood-bank registry row named
    # after its host hospital is the hospital's blood bank, not the hospital.
    forced = pd.Series(
        [
            E.registry_type(s, r)
            for s, r in zip(d["source_dataset"], d["facility_type_raw"])
        ],
        index=d.index,
    )
    renamed = forced.notna() & (forced != type0)
    type0 = forced.fillna(type0)
    d.loc[forced.notna(), "type_evidence"] = "source_registry"
    inferred = [
        E.infer_ownership(o, t, s, r)
        for o, t, s, r in zip(
            own_src, type0, d["source_dataset"], d["facility_type_raw"]
        )
    ]
    d["ownership_canon"] = [x[0] for x in inferred]
    d["ownership_evidence"] = [x[1] for x in inferred]
    d["type_canon"] = [E.refine_type(t, o) for t, o in zip(type0, d["ownership_canon"])]
    demoted = d["type_canon"] != type0
    d.loc[demoted, "type_evidence"] = "ownership_demoted"
    d["type_class"] = d["type_canon"].map(H.TYPE_CLASS)
    d["tier"] = d["type_canon"].map(H.PUBLIC_TIER).astype(float)
    # The types the v2 rules match on. v3 corrects some types below, and must
    # still rebuild v2's facilities exactly before its own pass runs.
    match_types = d[["type_canon", "type_class", "tier"]].copy()
    if cfg["public_tier"]:
        # 'SUB CENTER PIYALA PHC SEEKRI' and 'AYUSH CENTER AYURVED PHC HIRRI' were
        # typed as PHCs because the name contains 'PHC'.
        named = pd.Series(
            [
                P.named_kind(t, n)
                for t, n in zip(d["type_canon"], d["facility_name_norm"])
            ],
            index=d.index,
        )
        retyped = named != d["type_canon"]
        d.loc[retyped, "type_evidence"] = "name_other_kind"
        d["type_canon"] = named
        d["type_class"] = d["type_canon"].map(H.TYPE_CLASS)
        d["tier"] = d["type_canon"].map(H.PUBLIC_TIER).astype(float)
        step(
            f"  rows typed as a public tier whose own name says sub-centre or AYUSH: {int(retyped.sum()):,}"
        )

    dim_type = (
        d.groupby(["facility_type_raw", "type_canon", "type_evidence"], dropna=False)
        .size()
        .reset_index(name="n_records")
        .sort_values("n_records", ascending=False)
    )
    dim_own = (
        d.groupby(
            ["facility_ownership_raw", "ownership_canon", "ownership_evidence"],
            dropna=False,
        )
        .size()
        .reset_index(name="n_records")
        .sort_values("n_records", ascending=False)
    )
    step(
        f"  ownership filled from tier or source list: "
        f"{(d['ownership_evidence'].isin(['type_rule', 'source_rule'])).sum():,} records · "
        f"still unknown {(d['ownership_canon'] == 'UNKNOWN').mean():.1%}"
    )
    step(
        f"  private hospitals no longer typed as district / sub-district hospitals: {int(demoted.sum()):,}"
    )
    step(
        f"  blood-bank registry rows that the name rules had typed as something else: {int(renamed.sum()):,}"
    )
    d["sector"] = d["ownership_canon"].map(E.sector)

    # -------------------------------------------------------------- 3. pincode
    pin_col = d["pincode"].astype(str).str.extract(r"(\d{6})", expand=False)
    pin_col = pin_col.where(pin_col.str[0].isin(list("12345678")))
    pin_addr = d["address_raw"].where(pin_col.isna()).map(E.extract_pincode)
    d["pincode_key"] = pin_col.fillna(pin_addr)
    d["pincode_source"] = np.select(
        [pin_col.notna(), pin_addr.notna()], ["column", "address"], default=None
    )
    step(
        f"  pincode: {pin_col.notna().mean():.1%} from a column, "
        f"{d['pincode_key'].notna().mean():.1%} after reading addresses"
    )

    # ------------------------------------------------------------ 4. districts
    step("resolving districts against LGD …")
    state_in = d["state_norm"].copy()
    lgd_ref = L.load_lgd()
    geo, dim_district = L.resolve_districts(d, lgd_ref, aliases=L.load_aliases(lgd_ref))
    d["state_norm"] = geo["state_norm"].astype("object")
    for c in (
        "lgd_state_code",
        "lgd_district_code",
        "district",
        "district_method",
        "state_repaired",
    ):
        d[c] = geo[c].values
    d["district_canon"] = d["district"]
    methods = d["district_method"].value_counts()
    print(methods.to_string())
    step(
        f"  {d['lgd_district_code'].notna().mean():.2%} of records carry an LGD district code · "
        f"{d['lgd_district_code'].nunique()} districts · {int(d['state_repaired'].sum())} rows moved to another state"
    )

    # ------------------------------------------------------------- 5. match keys
    common = H.corpus_generic_tokens(d["facility_name_norm"].values)
    d["name_core"] = (
        d["facility_name_norm"].fillna("").map(lambda s: H.name_core(s, common))
    )
    d["name_strength"] = d["name_core"].map(H.name_strength)
    ph = d["phone"].astype(str).str.replace(r"\D", "", regex=True)
    ph = ph.str[-10:].where(ph.str.len() >= 10)
    d["phone_key"] = ph.where(ph.str[0].isin(list("6789")))
    # How many different names share each coordinate. One or two means a campus; forty
    # means a district centroid that unrelated villages were geocoded to.
    located = d["geo_in_bbox"].fillna(False).astype(bool)
    pt = d["latitude"].round(4).astype(str) + "," + d["longitude"].round(4).astype(str)
    names_at = d[located].groupby(pt[located])["facility_name_norm"].nunique()
    d["point_names"] = pt.map(names_at).where(located).fillna(0).astype(int)
    # In how many ~1 km cells does each name occur? One means a facility; forty means
    # a chain or a name every town has.
    cell = (
        d["latitude"].round(2).astype(str) + "," + d["longitude"].round(2).astype(str)
    )
    cells_of = cell[located].groupby(d.loc[located, "facility_name_norm"]).nunique()
    d["name_cells"] = d["facility_name_norm"].map(cells_of).fillna(0).astype(int)
    d["address_key"] = d["address_raw"].map(E.address_key)

    # ------------------------------------------------------- 6. entity resolution
    step("blocking …")
    block_df = d.rename(columns={"facility_name_norm": "name_norm"})[
        [
            "source_dataset",
            "source_facility_id",
            "name_norm",
            "name_core",
            "name_strength",
            "state_norm",
            "district_canon",
            "type_canon",
            "type_class",
            "tier",
            "latitude",
            "longitude",
            "geo_trust",
            "geo_in_bbox",
            "point_names",
            "pincode_key",
            "phone_key",
            "sector",
            "name_cells",
            "address_key",
        ]
    ]
    block_df = block_df.assign(**{c: match_types[c].values for c in match_types})
    pairs, block_stats, _ = R.candidate_pairs(block_df, same_point=True)
    print(block_stats.to_string(index=False))
    step(f"  {len(pairs):,} distinct candidate pairs")

    step("scoring …")
    scored = R.score_pairs(block_df, pairs, same_source="identical", guards=True)
    matched = scored[scored["match_rule"] != ""]
    step(
        f"  {len(matched):,} accepted ({len(matched) / max(len(scored), 1):.1%} of candidates)"
    )
    print(matched["match_rule"].value_counts().to_string())

    step("transitive closure …")
    cid = R.cluster(len(d), matched)
    if cfg["public_tier"]:
        # v3. Inside one district and one tier, pair the facilities built so far
        # across sources one-to-one. See eda/public_tier.py for why and how.
        n_before_public = pd.Series(cid).nunique()
        step(f"  {n_before_public:,} facilities before the public-tier pass")
        public = P.match(block_df.assign(village_raw=d["village_raw"].values), cid)
        print(public["match_rule"].value_counts().to_string())
        matched = pd.concat([matched, public], ignore_index=True)
        cid = R.cluster(len(d), matched)
    d["cluster_id"] = cid
    sizes = pd.Series(cid).value_counts()
    step(
        f"  {sizes.size:,} facilities from {len(d):,} records "
        f"({len(d) - sizes.size:,} records absorbed, {1 - sizes.size / len(d):.1%} reduction)"
    )
    step(
        f"  cluster sizes: max {sizes.max()} · "
        f"{(sizes > 5).sum():,} clusters over 5 · {(sizes > 10).sum():,} over 10"
    )

    # ---------------------------------------------------------- 7. facility ids
    if os.path.exists(PREV_DB):
        prev = duckdb.connect(PREV_DB, read_only=True)
        prev_map = prev.execute(
            "SELECT record_uid, facility_uid FROM facility_source_record"
        ).fetchdf()
        prev.close()
        prev_uid = d["record_uid"].map(
            dict(zip(prev_map["record_uid"], prev_map["facility_uid"]))
        )
    else:
        prev_uid = pd.Series([None] * len(d), dtype=object)
    d["prev_facility_uid"] = prev_uid.values
    d["facility_uid"], uid_crosswalk = R.inherit_uids(
        d["cluster_id"].values, prev_uid.values
    )
    n_prev = uid_crosswalk["prev_facility_uid"].nunique()
    n_kept = int(
        (uid_crosswalk["prev_facility_uid"] == uid_crosswalk["facility_uid"]).sum()
    )
    n_split = int((uid_crosswalk.groupby("prev_facility_uid").size() > 1).sum())
    if cfg["public_tier"] and n_split:
        # The pass only ever joins facilities. A split means the rules it ran
        # on are no longer the ones the previous build was made with.
        raise SystemExit(
            f"{n_split} {before} facilities were split: rebuild {before} first, then {version}"
        )
    step(
        f"  ids: {n_kept:,} of {n_prev:,} {before} ids carried over unchanged · "
        f"{n_prev - n_kept:,} merged into another id · {n_split:,} {before} facilities split"
    )

    # ----------------------------------------------------------- 8. specialties
    has_spec = d["specialty_raw"].notna() & d["specialty_code_system"].notna()
    spec_rows = []
    for uid, raw, system in zip(
        d.loc[has_spec, "facility_uid"],
        d.loc[has_spec, "specialty_raw"],
        d.loc[has_spec, "specialty_code_system"],
    ):
        for name in E.specialty_names(E.parse_specialty_codes(raw, system), system):
            spec_rows.append((uid, name))
    SPEC_ORDER = {
        n: i for i, n in enumerate(dict.fromkeys(r["specialty"] for r in E.CODEBOOK))
    }
    facility_specialty = (
        pd.DataFrame(spec_rows, columns=["facility_uid", "specialty"])
        .drop_duplicates()
        .assign(_o=lambda x: x["specialty"].map(SPEC_ORDER))
        .sort_values(["facility_uid", "_o"])
        .drop(columns="_o")
        .reset_index(drop=True)
    )
    spec_str = facility_specialty.groupby("facility_uid")["specialty"].agg("; ".join)
    spec_n = facility_specialty.groupby("facility_uid").size()
    dim_specialty = pd.DataFrame(E.CODEBOOK)
    step(
        f"  specialties decoded for {facility_specialty['facility_uid'].nunique():,} facilities "
        f"({has_spec.sum():,} records carry a specialty string)"
    )

    # ------------------------------------------------------- 9. canonical facility
    step("building the facility table …")
    d["prio"] = d["source_dataset"].map(SOURCE_PRIORITY).fillna(99).astype(int)
    type_rank = P.TYPE_RANK if cfg["public_tier"] else H.TYPE_RANK
    d["type_rank"] = d["type_canon"].map(type_rank).fillna(0).astype(int)

    core_len = d["name_core"].str.len()
    if cfg["public_tier"]:
        # 'primery health center' says nothing, however many letters it has, and
        # must not outrank 'PHC DUGLI' as the name of the facility both are in.
        cores = pd.Series(d["name_core"].unique())
        core_len = d["name_core"].map(dict(zip(cores, cores.map(P.informative_length))))
    votes = (
        P.name_votes(d["facility_uid"], d["name_core"]).values
        if cfg["public_tier"]
        else 0
    )
    clean = (
        d["name_core"].map(dict(zip(cores, cores.map(P.is_clean_name)))).values
        if cfg["public_tier"]
        else False
    )
    nm = d.assign(votes=votes, core_len=core_len, clean=clean).sort_values(
        ["facility_uid", "votes", "core_len", "clean", "prio"],
        ascending=[True, False, False, False, True],
    )
    name_pick = nm.groupby("facility_uid", sort=False).first()[
        ["facility_name_raw", "facility_name_norm", "name_core"]
    ]

    by_prio = d.sort_values(["facility_uid", "prio"])
    first_cols = [
        "address_raw",
        "city",
        "pincode_key",
        "phone_key",
        "email",
        "block_raw",
        "village_raw",
        "specialty_raw",
        "specialty_code_system",
        "is_24x7",
        "abdm_enabled",
    ]
    firsts = by_prio.groupby("facility_uid", sort=False)[first_cols].first()

    def _mode(s):
        m = s.dropna()
        return m.mode().iloc[0] if len(m) else None

    # State, district and code must describe the same place, so they are voted on together.
    d["place"] = (
        d["state_norm"].fillna("")
        + "|"
        + d["district"].fillna("")
        + "|"
        + d["lgd_district_code"].astype("Int64").astype(str)
        + "|"
        + d["lgd_state_code"].astype("Int64").astype(str)
    )
    trusted = d[d["geo_trust"].astype(bool)]
    pos = (
        trusted.groupby("facility_uid")[["latitude", "longitude"]]
        .median()
        .reindex(d["facility_uid"].unique())
        .fillna(d.groupby("facility_uid")[["latitude", "longitude"]].median())
    )
    if cfg["public_tier"]:
        # Records now merge across kilometres, and the median of two points that
        # far apart is a place neither source reported.
        moved = P.facility_positions(d).reindex(pos.index)
        n_moved = int((moved.sub(pos).abs().sum(axis=1) > 1e-9).sum())
        pos = moved
        step(f"  {n_moved:,} facilities take a reported point instead of a midpoint")

    agg = d.groupby("facility_uid").agg(
        n_source_records=("record_uid", "size"),
        n_sources=("source_dataset", "nunique"),
        sources=("source_dataset", lambda s: ",".join(sorted(set(s)))),
        place=("place", _mode),
        type_rank=("type_rank", "max"),
        ownership=("ownership_canon", lambda s: E.cluster_ownership(list(s))),
        bed_count=("bed_count", "max"),
        any_geo_trust=("geo_trust", "max"),
        first_snapshot=("source_snapshot_date", "min"),
        last_snapshot=("source_snapshot_date", "max"),
    )
    place = agg["place"].str.split("|", expand=True)
    agg["state"] = place[0].replace("", None)
    agg["district"] = place[1].replace("", None)
    agg["lgd_district_code"] = pd.to_numeric(place[2], errors="coerce").astype("Int64")
    agg["lgd_state_code"] = pd.to_numeric(place[3], errors="coerce").astype("Int64")

    RANK_TO_TYPE = {v: k for k, v in type_rank.items()}
    facility = agg.join(name_pick).join(firsts).join(pos).reset_index()
    facility["facility_type"] = [
        E.refine_type(RANK_TO_TYPE[r], o)
        for r, o in zip(facility["type_rank"], facility["ownership"])
    ]
    facility["type_class"] = facility["facility_type"].map(H.TYPE_CLASS)
    facility["specialties"] = facility["facility_uid"].map(spec_str)
    facility["n_specialties"] = (
        facility["facility_uid"].map(spec_n).fillna(0).astype(int)
    )
    # A large cluster is almost always a transitive chain, not a facility with many
    # records. Flag them rather than quietly shipping them as facts.
    facility["resolution_status"] = np.select(
        [
            facility["n_source_records"] > LARGE_CLUSTER,
            facility["n_sources"] > 1,
            facility["n_source_records"] > 1,
        ],
        ["REVIEW_LARGE_CLUSTER", "MERGED_CROSS_SOURCE", "MERGED_SAME_SOURCE"],
        default="SINGLE_SOURCE",
    )
    facility = facility.rename(
        columns={
            "facility_name_raw": "name",
            "facility_name_norm": "name_norm",
            "address_raw": "address",
            "pincode_key": "pincode",
            "phone_key": "phone",
            "block_raw": "block",
            "village_raw": "village",
        }
    )[
        [
            "facility_uid",
            "name",
            "name_norm",
            "name_core",
            "facility_type",
            "type_class",
            "ownership",
            "state",
            "district",
            "lgd_state_code",
            "lgd_district_code",
            "block",
            "village",
            "city",
            "pincode",
            "latitude",
            "longitude",
            "any_geo_trust",
            "phone",
            "email",
            "address",
            "bed_count",
            "specialties",
            "n_specialties",
            "specialty_raw",
            "specialty_code_system",
            "is_24x7",
            "abdm_enabled",
            "n_source_records",
            "n_sources",
            "sources",
            "resolution_status",
            "first_snapshot",
            "last_snapshot",
        ]
    ]
    step(
        f"  {len(facility):,} facilities · "
        f"{(facility.n_sources > 1).sum():,} confirmed by more than one source"
    )

    # ------------------------------------------------------------ 10. audit trail
    link = d[
        [
            "record_uid",
            "facility_uid",
            "prev_facility_uid",
            "source_dataset",
            "source_facility_id",
            "facility_name_raw",
            "facility_name_norm",
            "name_core",
            "address_raw",
            "state_norm",
            "district_norm",
            "district",
            "lgd_state_code",
            "lgd_district_code",
            "district_method",
            "state_repaired",
            "city",
            "pincode_key",
            "pincode_source",
            "latitude",
            "longitude",
            "geo_in_bbox",
            "geo_trust",
            "point_names",
            "facility_type_raw",
            "type_canon",
            "type_class",
            "type_evidence",
            "facility_ownership_raw",
            "ownership_canon",
            "ownership_evidence",
            "phone",
            "phone_key",
            "email",
            "specialty_raw",
            "specialty_code_system",
            "bed_count",
            "is_24x7",
            "abdm_enabled",
            "source_snapshot_date",
        ]
    ].copy()
    link["state_before_repair"] = state_in.where(
        d["state_repaired"].astype(bool)
    ).values

    uid = d["facility_uid"].values
    mp = matched.copy()
    mp["facility_uid"] = uid[mp["i"].values]
    mp["record_uid_a"] = d["record_uid"].values[mp["i"].values]
    mp["record_uid_b"] = d["record_uid"].values[mp["j"].values]
    match_pair = mp[
        [
            "facility_uid",
            "record_uid_a",
            "record_uid_b",
            "match_rule",
            "name_sim",
            "dist_km",
            "same_state",
            "same_district",
            "same_pincode",
            "same_phone",
            "generic_name",
        ]
    ]

    # ----------------------------------------------- 11. review sample (Gap 4)
    # Stratified so a reviewer sees every rule and the rejects nearest the boundary.
    # Labels live in their own file, keyed by the pair, so a rebuild never erases them.

    def _sample(frame, n, bucket):
        if frame.empty:
            return frame.assign(review_bucket=bucket)
        return frame.sample(min(n, len(frame)), random_state=7).assign(
            review_bucket=bucket
        )

    same_src = (
        d["source_dataset"].values[scored["i"].values]
        == d["source_dataset"].values[scored["j"].values]
    )
    near_miss = scored[
        (scored["match_rule"] == "")
        & ~same_src
        & (scored["dist_km"] <= R.D_CLOSE)
        & scored["name_sim"].between(70, R.S_NAME)
    ]
    veto_close = scored[
        scored["type_veto"] & ~same_src & (scored["dist_km"] <= R.D_SAME_POINT)
    ]
    # Same source, same spot, nearly the same name, and left apart: the recall check
    # on the decision to merge within a source on identity only.
    same_src_close = scored[
        (scored["match_rule"] == "")
        & same_src
        & (scored["dist_km"] <= R.D_SAME_POINT)
        & (scored["name_sim"] >= R.S_NAME)
    ]
    review = pd.concat(
        [
            _sample(matched[matched["match_rule"] == r], 25, f"accept:{r}")
            for r in sorted(matched["match_rule"].unique())
        ]
        + [
            _sample(near_miss, 60, "reject:near_miss"),
            _sample(veto_close, 25, "reject:type_veto"),
            _sample(same_src_close, 30, "reject:same_source_close"),
        ]
    )
    for side, k in (("a", "i"), ("b", "j")):
        ix = review[k].values
        review[f"name_{side}"] = d["facility_name_raw"].values[ix]
        review[f"address_{side}"] = d["address_raw"].values[ix]
        review[f"src_{side}"] = d["source_dataset"].values[ix]
        review[f"type_{side}"] = d["type_canon"].values[ix]
        review[f"district_{side}"] = d["district"].values[ix]
        review[f"uid_{side}"] = d["record_uid"].values[ix]
    review["label"] = ""
    review = review[
        [
            "review_bucket",
            "label",
            "match_rule",
            "name_sim",
            "dist_km",
            "name_a",
            "name_b",
            "address_a",
            "address_b",
            "src_a",
            "src_b",
            "type_a",
            "type_b",
            "district_a",
            "district_b",
            "generic_name",
            "uid_a",
            "uid_b",
        ]
    ]
    if os.path.exists(LABELS_CSV):
        lab = pd.read_csv(LABELS_CSV, dtype=str, keep_default_na=False)
        review = review.merge(lab, on=["uid_a", "uid_b"], how="left")
    review.to_csv(REVIEW_CSV, index=False)
    step(f"  wrote {len(review)} pairs for review -> {REVIEW_CSV}")

    # ------------------------------------------------------------------ 12. write
    step(f"writing {version} …")
    tier_mixed = (
        d[d["tier"].notna()].groupby("facility_uid")["tier"].nunique() > 1
    ).sum()
    build_stats = {
        "source_records": int(len(d)),
        "facilities": int(len(facility)),
        "reduction_pct": round(100 * (1 - len(facility) / len(d)), 2),
        "multi_source_facilities": int((facility.n_sources > 1).sum()),
        "same_source_merged_facilities": int(
            (facility.resolution_status == "MERGED_SAME_SOURCE").sum()
        ),
        "candidate_pairs": int(len(pairs)),
        "accepted_pairs": int(len(matched)),
        "rules": matched["match_rule"].value_counts().to_dict(),
        "blocking": block_stats.to_dict("records"),
        "district_methods": {k: int(v) for k, v in methods.items()},
        "lgd_districts": int(d["lgd_district_code"].nunique()),
        "records_with_lgd_district_pct": round(
            100 * float(d["lgd_district_code"].notna().mean()), 2
        ),
        "rows_moved_to_another_state": int(d["state_repaired"].sum()),
        "pincode_pct": round(100 * float(d["pincode_key"].notna().mean()), 2),
        "ownership_unknown_pct": round(
            100 * float((d["ownership_canon"] == "UNKNOWN").mean()), 2
        ),
        "facilities_with_specialties": int((facility.n_specialties > 0).sum()),
        f"{before}_ids_carried_over": n_kept,
        f"{before}_ids_merged_away": int(n_prev - n_kept),
        f"{before}_ids_split": n_split,
        "max_cluster_size": int(sizes.max()),
        "large_clusters": int((sizes > LARGE_CLUSTER).sum()),
        "clusters_mixing_public_tiers": int(tier_mixed),
        **(
            {
                "facilities_before_public_tier_pass": int(n_before_public),
                "rows_retyped_by_their_own_name": int(retyped.sum()),
                "public_tier_pairs": int(len(public)),
                "facilities_at_a_reported_point": n_moved,
            }
            if cfg["public_tier"]
            else {}
        ),
        "validated": False,
        "validation_note": (
            f"No human-labeled pair set exists. eda/er_review_sample_{version}.csv is the "
            "input; eda/review_stats.py reports agreement with whatever labels exist."
        ),
    }

    if os.path.exists(OUT_DB):
        os.remove(OUT_DB)
    out = duckdb.connect(OUT_DB)
    for name, frame in [
        ("facility", facility),
        ("facility_source_record", link),
        ("match_pair", match_pair),
        ("dim_district", dim_district),
        ("dim_facility_type", dim_type),
        ("dim_ownership", dim_own),
        ("dim_specialty", dim_specialty),
        ("facility_specialty", facility_specialty),
        ("uid_crosswalk", uid_crosswalk),
    ]:
        out.register("frame_df", frame)
        out.execute(f"CREATE TABLE {name} AS SELECT * FROM frame_df")
        out.unregister("frame_df")
    out.execute(
        "CREATE TABLE build_stats AS SELECT ? AS payload", [json.dumps(build_stats)]
    )

    # PII-free by construction: NIN's `Coder` column never enters v0, so it cannot
    # reach v2. Both views are safe for the agent to bind to.
    out.execute("""
        CREATE OR REPLACE VIEW v_facility AS
        SELECT facility_uid, name, name_norm, name_core, facility_type, type_class,
               ownership, state, district, lgd_state_code, lgd_district_code,
               block, village, city, pincode,
               latitude, longitude, any_geo_trust AS geo_trust, phone, email, address,
               bed_count, specialties, n_specialties, specialty_raw, specialty_code_system,
               is_24x7, abdm_enabled,
               n_source_records, n_sources, sources, resolution_status,
               first_snapshot, last_snapshot
        FROM facility
    """)
    out.execute("""
        CREATE OR REPLACE VIEW v_source_record AS
        SELECT record_uid, facility_uid, prev_facility_uid, source_dataset, source_facility_id,
               facility_name_raw AS name, facility_name_norm AS name_norm, name_core,
               address_raw AS address, state_norm AS state, state_before_repair, state_repaired,
               district, district_norm AS district_raw, lgd_state_code, lgd_district_code,
               district_method, city, pincode_key AS pincode, pincode_source,
               latitude, longitude, geo_in_bbox, geo_trust,
               facility_type_raw, type_canon AS facility_type, type_class, type_evidence,
               facility_ownership_raw, ownership_canon AS ownership, ownership_evidence,
               phone_key AS phone, email, specialty_raw, specialty_code_system,
               bed_count, is_24x7, abdm_enabled, source_snapshot_date
        FROM facility_source_record
    """)
    out.close()
    step(f"wrote {OUT_DB}")
    print(
        json.dumps({k: v for k, v in build_stats.items() if k != "blocking"}, indent=2)
    )


if __name__ == "__main__":
    build()
