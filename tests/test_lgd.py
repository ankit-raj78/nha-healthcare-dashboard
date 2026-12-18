import numpy as np
import pandas as pd
import pytest

import lgd as L

MINI_LGD = pd.DataFrame(
    [
        (30, "Goa", 551, "North Goa"),
        (30, "Goa", 552, "South Goa"),
        (27, "Maharashtra", 500, "Buldhana"),
        (27, "Maharashtra", 466, "Ahilyanagar"),
        (27, "Maharashtra", 467, "Dharashiv"),
        (27, "Maharashtra", 468, "Latur"),
        (29, "Karnataka", 520, "Ballari"),
        (29, "Karnataka", 521, "Vijayanagara"),
        (24, "Gujarat", 438, "Banas Kantha"),
        (18, "Assam", 300, "Sribhumi"),
        (18, "Assam", 301, "Cachar"),
        (9, "Uttar Pradesh", 140, "Prayagraj"),
        (9, "Uttar Pradesh", 141, "Rampur"),
        (7, "Delhi", 77, "New Delhi"),
    ],
    columns=["state_code", "state_name", "district_code", "district_name"],
)

# Rough real-world positions, so the geographic steps have something to stand on.
AT = {
    "buldhana": (20.53, 76.18),
    "south_goa": (15.27, 74.05),
    "prayagraj": (25.44, 81.85),
    "rampur": (28.80, 79.03),
    "sribhumi": (24.87, 92.36),
    "cachar": (24.83, 92.78),
    "north_goa": (15.55, 73.90),
    "latur": (18.40, 76.57),
    "near_buldhana": (21.20, 76.18),
    "ballari": (15.14, 76.92),
    "vijayanagara": (15.27, 76.39),
    "hampi": (15.33, 76.46),
}


def rec(source, state, district, at=None, code=None, orig=None, trust=True):
    lat, lon = AT[at] if at else (np.nan, np.nan)
    return dict(
        source_dataset=source,
        state_norm=state,
        district_norm=district,
        latitude=lat,
        longitude=lon,
        geo_trust=bool(at) and trust,
        src_lgd_district_code=code,
        district_orig_raw=orig,
    )


def resolve(rows, aliases=None):
    d = pd.DataFrame(rows)
    lgd = L.prepare_lgd(MINI_LGD)
    alias_map = (
        L.prepare_aliases(
            pd.DataFrame(
                aliases, columns=["state_norm", "spelling", "kind", "targets"]
            ),
            lgd,
        )
        if aliases
        else None
    )
    out, dim = L.resolve_districts(d, lgd, aliases=alias_map)
    return out.reset_index(drop=True), dim


def anchors(state, district, at, n=4):
    return [rec("PHC", state, district, at) for _ in range(n)]


# ------------------------------------------------------------ name matching
def test_exact_name_inside_the_state_gets_its_lgd_code():
    out, _ = resolve([rec("PHC", "ASSAM", "CACHAR")])
    assert out.loc[0, "lgd_district_code"] == 301
    assert out.loc[0, "district_method"] == "name_exact"
    assert out.loc[0, "lgd_state_code"] == 18


def test_spacing_differences_are_not_spelling_differences():
    out, _ = resolve([rec("PHC", "GUJARAT", "BANASKANTHA")])
    assert out.loc[0, "lgd_district_code"] == 438
    assert out.loc[0, "district_method"] == "name_exact"


def test_a_one_letter_typo_matches_fuzzily():
    out, _ = resolve([rec("PHC", "MAHARASHTRA", "BULDANA")])
    assert out.loc[0, "lgd_district_code"] == 500
    assert out.loc[0, "district_method"] == "name_fuzzy"


def test_directional_districts_never_match_each_other():
    out, _ = resolve([rec("PHC", "GOA", "EAST GOA")])
    assert pd.isna(out.loc[0, "lgd_district_code"])


def test_a_name_is_only_looked_up_inside_its_own_state():
    out, _ = resolve([rec("PHC", "GOA", "RAMPUR")])
    assert pd.isna(out.loc[0, "lgd_district_code"])
    assert out.loc[0, "district_method"] == "unresolved"


def test_our_state_spellings_map_to_lgd_states():
    out, _ = resolve([rec("PHC", "NCT OF DELHI", "NEW DELHI")])
    assert out.loc[0, "lgd_state_code"] == 7
    assert out.loc[0, "lgd_district_code"] == 77


def test_the_resolved_district_carries_the_lgd_spelling():
    out, _ = resolve([rec("PHC", "GUJARAT", "BANASKANTHA")])
    assert out.loc[0, "district"] == "BANAS KANTHA"


# ---------------------------------------------------------- NHA source codes
def test_nha_code_carries_a_renamed_district():
    out, _ = resolve([rec("NHA", "ASSAM", "KARIMGANJ", code=300, orig="karimganj")])
    assert out.loc[0, "lgd_district_code"] == 300
    assert out.loc[0, "district_method"] == "source_code"
    assert out.loc[0, "district"] == "SRIBHUMI"


def test_rename_learned_from_nha_applies_to_other_sources():
    rows = [
        rec("NHA", "ASSAM", "KARIMGANJ", code=300, orig="karimganj") for _ in range(3)
    ]
    rows.append(rec("PMJAY", "ASSAM", "KARIMGANJ"))
    out, _ = resolve(rows)
    assert out.loc[3, "lgd_district_code"] == 300
    assert out.loc[3, "district_method"] == "alias_nha"


def test_nha_code_not_in_lgd_is_not_trusted():
    out, _ = resolve([rec("NHA", "ASSAM", "NOWHERE", code=99999, orig="nowhere")])
    assert pd.isna(out.loc[0, "lgd_district_code"])


# ------------------------------------------------------- wrong-state repair
def test_nha_row_filed_under_the_wrong_state_is_moved_to_where_it_sits():
    rows = anchors("MAHARASHTRA", "BULDHANA", "buldhana") + anchors(
        "GOA", "SOUTH GOA", "south_goa"
    )
    rows.append(
        rec("NHA", "GOA", "SOUTH GOA", at="buldhana", code=552, orig="buldhana")
    )
    out, _ = resolve(rows)
    fixed = out.iloc[-1]
    assert fixed["lgd_district_code"] == 500
    assert fixed["state_norm"] == "MAHARASHTRA"
    assert fixed["lgd_state_code"] == 27
    assert bool(fixed["state_repaired"]) is True
    assert fixed["district_method"] == "repaired_from_source_name"


def test_wrong_state_suspect_without_coordinates_is_left_unresolved_not_guessed():
    rows = anchors("MAHARASHTRA", "BULDHANA", "buldhana") + anchors(
        "GOA", "SOUTH GOA", "south_goa"
    )
    rows.append(rec("NHA", "GOA", "SOUTH GOA", code=552, orig="buldhana"))
    out, _ = resolve(rows)
    last = out.iloc[-1]
    assert pd.isna(last["lgd_district_code"])
    assert last["state_norm"] == "GOA"
    assert last["district_method"] == "conflict_unresolved"


def test_suspect_that_really_sits_in_its_coded_district_keeps_the_code():
    rows = anchors("MAHARASHTRA", "BULDHANA", "buldhana") + anchors(
        "GOA", "SOUTH GOA", "south_goa"
    )
    rows.append(
        rec("NHA", "GOA", "SOUTH GOA", at="south_goa", code=552, orig="buldhana")
    )
    out, _ = resolve(rows)
    assert out.iloc[-1]["lgd_district_code"] == 552
    assert out.iloc[-1]["state_norm"] == "GOA"


def test_misfiled_row_whose_source_name_matches_no_district_goes_to_the_district_it_sits_in():
    # The original name is an abolished district, so there is nothing to look it up
    # against; the coordinates are the only evidence left.
    rows = anchors("UTTAR PRADESH", "RAMPUR", "rampur") + anchors(
        "GOA", "NORTH GOA", "north_goa"
    )
    rows.append(rec("NHA", "GOA", "NORTH GOA", at="rampur", code=551, orig="sanchor"))
    out, _ = resolve(rows)
    fixed = out.iloc[-1]
    assert fixed["lgd_district_code"] == 141
    assert fixed["state_norm"] == "UTTAR PRADESH"
    assert fixed["district_method"] == "repaired_by_location"


def test_rows_left_alone_are_not_marked_repaired():
    out, _ = resolve([rec("PHC", "ASSAM", "CACHAR")])
    assert bool(out.loc[0, "state_repaired"]) is False


# ------------------------------------------------------------ geography
def test_old_name_is_resolved_by_where_its_facilities_are():
    rows = anchors("UTTAR PRADESH", "PRAYAGRAJ", "prayagraj") + anchors(
        "UTTAR PRADESH", "RAMPUR", "rampur"
    )
    rows += [rec("NIN", "UTTAR PRADESH", "ALLAHABAD", at="prayagraj") for _ in range(4)]
    rows.append(
        rec("NIN", "UTTAR PRADESH", "ALLAHABAD")
    )  # no coordinates: follows the string
    out, _ = resolve(rows)
    assert set(out.loc[out["district_norm"] == "ALLAHABAD", "lgd_district_code"]) == {
        140
    }
    assert set(out.loc[out["district_norm"] == "ALLAHABAD", "district_method"]) == {
        "geo_string"
    }


def test_string_spread_over_two_districts_is_assigned_record_by_record():
    rows = anchors("ASSAM", "SRIBHUMI", "sribhumi") + anchors(
        "ASSAM", "CACHAR", "cachar"
    )
    rows += [rec("NIN", "ASSAM", "BARAK VALLEY", at="sribhumi") for _ in range(3)]
    rows += [rec("NIN", "ASSAM", "BARAK VALLEY", at="cachar") for _ in range(3)]
    rows.append(rec("NIN", "ASSAM", "BARAK VALLEY"))
    out, _ = resolve(rows)
    split = out[out["district_norm"] == "BARAK VALLEY"]
    assert list(split["lgd_district_code"].iloc[:6]) == [300, 300, 300, 301, 301, 301]
    assert set(split["district_method"].iloc[:6]) == {"geo_record"}
    assert pd.isna(split["lgd_district_code"].iloc[6])
    assert split["district_method"].iloc[6] == "unresolved"


def test_unresolved_district_keeps_its_original_spelling():
    out, _ = resolve([rec("PHC", "GOA", "RAMPUR")])
    assert out.loc[0, "district"] == "RAMPUR"


def test_named_district_a_little_beyond_its_usual_reach_still_wins_over_a_stranger():
    # The row says Buldhana and sits 75 km from where Buldhana's facilities are.
    # That is far for a district, but the name is the row's own testimony.
    rows = anchors("MAHARASHTRA", "BULDHANA", "buldhana") + anchors(
        "GOA", "SOUTH GOA", "south_goa"
    )
    rows.append(
        rec("NHA", "GOA", "SOUTH GOA", at="near_buldhana", code=552, orig="buldhana")
    )
    out, _ = resolve(rows)
    assert out.iloc[-1]["lgd_district_code"] == 500
    assert out.iloc[-1]["district_method"] == "repaired_from_source_name"


# ------------------------------------------------------------ reviewed aliases
def test_reviewed_rename_wins_even_when_every_facility_sits_nearer_another_district():
    # Dharashiv has no resolved facilities yet, so geography alone would hand the
    # whole of OSMANABAD to its neighbour.
    rows = anchors("MAHARASHTRA", "LATUR", "latur")
    rows += [rec("NIN", "MAHARASHTRA", "OSMANABAD", at="latur") for _ in range(4)]
    out, _ = resolve(
        rows, aliases=[("MAHARASHTRA", "OSMANABAD", "rename", "Dharashiv")]
    )
    moved = out[out["district_norm"] == "OSMANABAD"]
    assert set(moved["lgd_district_code"]) == {467}
    assert set(moved["district_method"]) == {"alias"}


def test_alias_whose_target_is_not_a_district_of_that_state_is_rejected():
    lgd = L.prepare_lgd(MINI_LGD)
    bad = pd.DataFrame(
        [("GOA", "PANJIM", "rename", "Dharashiv")],
        columns=["state_norm", "spelling", "kind", "targets"],
    )
    with pytest.raises(ValueError, match="Dharashiv"):
        L.prepare_aliases(bad, lgd)


def test_split_district_sends_each_facility_to_the_nearer_successor():
    rows = anchors("KARNATAKA", "BALLARI", "ballari") + anchors(
        "KARNATAKA", "VIJAYANAGARA", "vijayanagara"
    )
    rows += [
        rec("NIN", "KARNATAKA", "BELLARY", at="ballari"),
        rec("NIN", "KARNATAKA", "BELLARY", at="hampi"),
    ]
    out, _ = resolve(
        rows, aliases=[("KARNATAKA", "BELLARY", "split", "Ballari|Vijayanagara")]
    )
    split = out[out["district_norm"] == "BELLARY"]
    assert list(split["lgd_district_code"]) == [520, 521]
    assert set(split["district_method"]) == {"alias_split"}


def test_split_district_without_coordinates_goes_to_the_first_listed_successor():
    rows = anchors("KARNATAKA", "BALLARI", "ballari") + [
        rec("NIN", "KARNATAKA", "BELLARY")
    ]
    out, _ = resolve(
        rows, aliases=[("KARNATAKA", "BELLARY", "split", "Ballari|Vijayanagara")]
    )
    assert out.iloc[-1]["lgd_district_code"] == 520
    assert out.iloc[-1]["district_method"] == "alias_split_default"


def test_abolished_district_goes_to_its_principal_parent_and_says_so():
    out, _ = resolve(
        [rec("NHA", "MAHARASHTRA", "NEW BULDHANA", code=99999, orig="new buldhana")],
        aliases=[("MAHARASHTRA", "NEW BULDHANA", "parent", "Buldhana")],
    )
    assert out.loc[0, "lgd_district_code"] == 500
    assert out.loc[0, "district_method"] == "alias_parent"


def test_placeholder_district_is_never_mapped_as_if_it_were_a_spelling():
    rows = anchors("UTTAR PRADESH", "PRAYAGRAJ", "prayagraj")
    rows += [rec("NIN", "UTTAR PRADESH", "NA", at="prayagraj") for _ in range(4)]
    rows.append(rec("NIN", "UTTAR PRADESH", "NA"))
    out, dim = resolve(rows)
    na = out[out["district_norm"] == "NA"]
    assert list(na["district_method"]) == ["geo_record"] * 4 + ["unresolved"]
    assert "geo_string" not in set(dim["district_method"])


def test_shipped_alias_file_names_only_real_lgd_districts():
    lgd = L.load_lgd()
    aliases = L.load_aliases(lgd)
    assert len(aliases) > 100
    assert aliases[("MAHARASHTRA", "OSMANABAD")][0] == "rename"


# ---------------------------------------------------------------- audit
def test_dim_table_has_one_row_per_string_and_method_with_counts():
    rows = [rec("PHC", "ASSAM", "CACHAR") for _ in range(3)] + [
        rec("PHC", "GOA", "RAMPUR")
    ]
    _, dim = resolve(rows)
    cachar = dim[
        (dim["state_norm"] == "ASSAM") & (dim["district_norm"] == "CACHAR")
    ].iloc[0]
    assert cachar["n_records"] == 3 and cachar["lgd_district_code"] == 301
    assert (
        dim.loc[dim["district_norm"] == "RAMPUR", "district_method"].iloc[0]
        == "unresolved"
    )


def test_reference_file_loads_all_districts():
    lgd = L.load_lgd()
    assert len(lgd) == 777
    assert lgd["district_code"].is_unique
