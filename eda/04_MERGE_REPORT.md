# v1 — Homogenization and merge

`db/facilities_v1.duckdb`. Built by `eda/build_v1.py` from `db/facilities_v0.duckdb`
in ~80 seconds. v0 is untouched and still rebuildable.

**341,720 source records → 323,359 facilities.** 18,361 records absorbed (5.4%).
13,491 facilities are confirmed by more than one source.

This closes Gaps 2, 3 and 4 of `03_GAP_REGISTER.md` to the extent they can be
closed without external data. Gaps 1 (specialty codebook) and 5 (beds) are
document hunts and remain open.

---

## What changed

| | v0 | v1 |
|---|---|---|
| grain | one row per source record | **one row per facility** |
| `count(*)` | upper bound on facilities | a facility count |
| `facility_type` | 56 raw strings | **22-value enum**, 99.6% populated |
| `ownership` | 15 raw strings | **5-value enum**, 82% resolved |
| `district` | 1,051 spellings | **914 canonical** |
| provenance | — | `v_source_record.facility_uid` + `match_pair` audit trail |

Two views, both PII-free by construction (NIN's `Coder` never enters v0):

- `v_facility` — 323,359 rows, one per facility
- `v_source_record` — 341,720 rows, joins on `facility_uid`

---

## Gap 3 — controlled vocabularies

`facility_type` is derived from **name tokens first** (70% of rows), the source's
own type column second. The source column had to be demoted: PHC/CHC carry the
filename tier with a ~4% leak, and NHP's was a constant injected at ingest.

```
SUB_CENTRE 86,587 · PHC 52,053 · HOSPITAL 44,568 · PHARMACY 29,659 ·
WELLNESS_CENTRE 28,123 · CLINIC 17,904 · CHC 13,974 · DIAGNOSTIC_LAB 10,878 ·
DISPENSARY 7,686 · AYUSH 6,951 · MATERNITY_HOME 5,452 · DENTAL 5,319 ·
BLOOD_BANK 3,400 · DISTRICT_HOSPITAL 2,978 · MEDICAL_COLLEGE 2,183 ·
BLOOD_STORAGE_UNIT 1,473 · UNKNOWN 1,256 · OTHER 858 · SUB_DISTRICT_HOSPITAL 761 ·
IMAGING_CENTRE 722 · PHYSIOTHERAPY 344 · DIALYSIS_CENTRE 230
```

"How many CHCs are there" is now `WHERE facility_type = 'CHC'` instead of an
IN-list of three spellings. Every raw → canonical mapping is in `dim_facility_type`
and `dim_ownership`, so a disputed call can be found and changed.

**Judgement call to be aware of:** `WELLNESS_CENTRE` (28,123) is mostly PHCs and
sub-centres relabelled HWCs under Ayushman Bharat. Counting "PHCs" may or may not
warrant including them. The enum keeps them separate so the choice stays visible.

## Gap 2 — district clustering

Spellings are clustered **within state** (Bijapur exists in both Karnataka and
Chhattisgarh), greedily, most-frequent-first, so the canonical form is always the
commonest spelling in that state. Threshold 86 on `token_sort_ratio`.

Guards matter more than the threshold. Without them:

- `BANGALORE R` and `BANGALORE U` — Bengaluru Rural and Urban, two districts —
  both collapse into `BANGALORE` at similarity 90
- `NORTH GOA` / `SOUTH GOA` merge at 89, `PURBA` / `PASCHIM BARDHAMAN` at 82

So directional tokens, numeric tokens, single-letter tokens and the first letter
must all agree exactly. The drop from threshold 90 to 86 was verified pair by
pair: 20 variants, 571 records, no false merges.

**914 canonical values against ~790 real districts.** The residual is renames, not
typos — Gurgaon/Gurugram, Allahabad/Prayagraj are different strings by any
measure. Only the LGD district master fixes those; the gap register's item #2
still stands.

## Gap 4 — entity resolution

**Blocking is geo-primary**, five passes unioned to 1.45M candidate pairs:

| pass | why |
|---|---|
| `geo_grid` ~1.1 km | the primary path, 285K trusted coordinates |
| `geo_grid_offset` | same grid shifted half a cell — catches pairs 40 m apart that straddle a boundary |
| `name_district` | for the 56,090 rows whose geo cannot be trusted |
| `phone` | exact dialable number |
| `pincode_name` | pincode present, geo absent |

No block exceeded the 400-row cap, so nothing was dropped.

**Matching is rule-based, not a tuned score.** Each accepted pair is stamped with
the rule that caused it, so a wrong cluster traces to a rule and the rule can be
changed. 21,401 pairs accepted (1.5% of candidates):

| rule | n | condition |
|---|---:|---|
| R5_GEO_GENERIC | 8,263 | ≤150 m, one name identifies nothing, types identical |
| R2_SAME_POINT | 6,240 | ≤50 m, name sim ≥70 |
| R3_GEO_NAME | 2,550 | ≤500 m, name sim ≥85, both names strong |
| R6_GEO_MEDIUM | 1,592 | ≤150 m, one-token names, sim ≥85 |
| R4_GEO_LOOSE | 1,336 | ≤1.5 km, sim ≥95, both names strong |
| R7_NAME_DIST | 1,205 | no usable geo, same district, sim ≥95, core ≥10 chars |
| R1_PHONE | 144 | same dialable phone, same state, ≤25 km |
| R8_PIN_NAME | 71 | no usable geo, same pincode, sim ≥95 |

Every rule pairs a distance budget with a name-strength requirement: the further
apart two records are, the more the name has to carry.

### Vetoes

- **Different hard type class** (BLOOD / CARE / DIAG / RETAIL). A blood bank
  shares its host hospital's coordinate and must not absorb it.
- **Different rung of the public-health ladder** (sub-centre → PHC → CHC → SDH →
  district hospital → medical college). These are *co-located by design*, so
  proximity is not evidence. This is what stops `KARAHALLI B SUBCENTER` merging
  with `PHC KARAHALLI` 126 m away. `WELLNESS_CENTRE` is deliberately outside the
  ladder, because HWC/PHC pairs usually *are* the same building.
- **Same source dataset** — v0 already deduplicated within source; re-merging
  there would silently overrule that decision.

---

## Three defects found by auditing the first build

Worth recording, because each produced plausible-looking output.

**1. `token_set_ratio` scores 100 on subsets.** Cores of `AYURVEDA` and
`AYURVEDA VECHOOCHIRA` matched perfectly, chaining **66 distinct ayurveda
dispensaries across a whole district** into one facility. Fixed by using
`token_sort_ratio`, for which subset agreement is not identity.

**2. Hand-listed stopwords will always miss one.** The list had `DISPENSARY` but
not `AYURVEDA`. Non-identifying tokens are now learned from the corpus — any
token in more than 500 records (135 of them) cannot single out a facility.

**3. A shared phone is not proximity.** A district health office number appears
against every CHC in the district, and merged two 90 km apart. R1 now requires
same state and ≤25 km.

Between them these accounted for the difference between a 9.2% reduction (wrong)
and 5.4% (defensible).

---

## What is NOT established

**There is no precision or recall figure.** No labeled pair set exists, so the
5.4% reduction is an unvalidated number. This is exactly where the prior merge
failed, and no amount of further tuning substitutes for labels.

`eda/er_review_sample.csv` is the input for fixing that: **285 pairs**, stratified
across every accepted rule plus two reject bands (near-misses at 70–85 similarity
within 500 m, and pairs the type veto killed at the same coordinate). Fill in the
`label` column with `match` / `no` and precision becomes measurable per rule.

**Known residuals:**

- **67 clusters mix public-health tiers** despite the veto. Transitive closure
  admits A~B and B~C even where A~C is vetoed. 67 of 323,359 — reported, not
  silently accepted.
- **12 clusters exceed 8 records** and are flagged `REVIEW_LARGE_CLUSTER`. Some
  are genuine (21 near-identical `HCG CANCER CENTRE` rows at one coordinate),
  others are chains.
- **Transitivity surfaced within-source duplicates that v0 missed** — 2,676 extra
  NHA records, 182 NIN, 156 PMGSY. They only merged because a record from a third
  source bridged them, which means the same-source veto is now hiding known
  duplicates. Lifting it is the obvious next experiment.
- **The matcher is conservative by choice.** A false merge destroys a facility
  and is invisible; a missed merge leaves the count high and is visible. Given no
  labels, we take the visible error, so **totals still lean high**.

## Next

1. Label `er_review_sample.csv` (~1 hour). Until then, no accuracy claim is honest.
2. Fetch the LGD district master — closes the last ~120 district spellings and
   makes the tier veto verifiable against real boundaries.
3. Re-test the same-source veto against the labeled set.

---

# v2 — what v1 left open

`db/facilities_v2.duckdb`, built by `eda/build_v2.py` from `db/facilities_v0.duckdb`
in about a minute. v1 is untouched: with default arguments `resolve.py` still
reproduces v1's 21,401 accepted pairs and 323,359 facilities exactly.

**341,720 source records → 317,625 facilities.** 24,095 records absorbed (7.1%).
12,727 facilities are confirmed by more than one source; 6,792 are one source
listing the same facility more than once.

The three items under "Next" above: LGD is done, the same-source veto is lifted,
and the labels are half done (a model has labeled them; a person has not).

## Districts → LGD codes

99.8% of records carry an LGD district code, across 757 of LGD's 777 districts.
The 20 with no facility were all created since 2021. `district_method` records
how each record got its code:

| method | records | what it means |
|---|---:|---|
| `source_code` | 260,901 | NHA ships an LGD code on every row |
| `name_exact` | 69,642 | spelling equals an LGD district of that state |
| `alias` | 5,661 | reviewed rename or spelling (`reference/district_aliases.csv`) |
| `name_fuzzy` | 2,766 | guarded near-match inside the state |
| `alias_split` (+ default) | 908 | district since split: nearest of its named successors |
| `alias_parent` | 778 | six Rajasthan districts abolished in 2024 → principal parent |
| `repaired_*` | 204 | NHA row whose code was wrong; see below |
| `alias_nha` | 64 | spelling NHA itself ties to a code |
| `geo_record` | 67 | placeholder district ("NA", "UNKNOWN"): nearest district |
| `unresolved`, `conflict_unresolved` | 729 | no district; mostly blank in the source |

**Geography alone was tried first and was wrong in ways that looked fine.** With
no polygons, "which district is this in" has to mean "which district's facilities
is it nearest". A district with no resolved facilities yet attracts nothing, so
all of OSMANABAD went to Latur and Beed instead of Dharashiv. A large district
loses its edges, so a quarter of AHMADNAGAR went to Nashik. That is why renames
are a reviewed table, checked against LGD at load, and geography is the last resort.

**NHA's state labels (Gap 6a).** The Goa finding was real but narrow. NHA's state
agrees with its own pincode zone on 99.8% of rows. The rows that are wrong come
from districts NHA mis-filed wholesale: their original district name survives
(`buldhana`, `jangoan`, `dehradun`) while the state and the derived code do not.
A code is overturned only when the original name is nothing like the coded
district *and* the coordinates are nowhere near it. 115 rows moved state; the
pincode agrees with the new state on 99% of them and agreed with the old one on 53%.

## Duplicates inside one source

v0 removes exact duplicate rows only. NHA still lists 3,146 of its own facility
ids twice and registers many hospitals several times under different ids (Jorhat
Medical College: five). v1's same-source veto hid all of them.

| rule | n | condition |
|---|---:|---|
| R0_SAME_ID | 3,152 | same source, same source facility id |
| R9_IDENTICAL_STRONG | 3,152 | identical name, ≤50 m, same type and district; on a stacked point the pincode must agree too, and for a chain's name the address |
| R10_IDENTICAL_MEDIUM | 2,710 | as R9 for a one-word name, and only where ≤3 names share the point |

These merge on identity, never on similarity: the fuzzy rules stay closed to
same-source pairs. They also work at coordinates v1 distrusted. v1 treats any
point shared by three records as a centroid, which is exactly what a hospital
registered five times at its real location looks like.

Rows sharing an identical name and coordinate but still separate: 17,632 in v1,
4,880 in v2. What remains is generic names and stacked centroids, left alone on purpose.

## v1 rules tightened

`score_pairs(..., guards=True)`. Each guard answers a failure that was seen, and
has a test named for it in `tests/test_resolve_v2.py`.

Found by reading v1's largest clusters:

- **Numbers.** `name_core` drops tokens of two characters or fewer, so sector,
  ward and unit numbers never reached the score. Every `Civil Dispensary
  Sector-NN` in Chandigarh was one 20-record facility.
- **R5.** A name with no identifying word could absorb any same-typed neighbour
  within 150 m. Sound on the public ladder; off it, `Care Hospital` swallowed
  eleven hospitals on one road in Bareilly. About 800 such pairs, nearly all
  wrong on inspection. Off the ladder the two names must now all but agree.

Found by the review pass below:

- **Blood banks.** The blood-bank registry (CDAC_BB) names a sixth of its rows
  after the host hospital. The name-first type rules read those 937 rows as
  hospitals and colleges, and 277 had merged into the host. A registry's own
  type now outranks the name. Blood-bank facilities: 4,873 → 5,789.
- **Types.** A shared place name is not a shared facility: a dispensary is not
  the PHC, a clinic is not the hospital, a wellness centre is never the CHC.
  `resolve._compatible_types` lists what may still pair (a wellness centre with
  the PHC or sub-centre it was; a hospital named without its tier with a CHC,
  SDH, DH or medical college).
- **Sector.** A government and a private facility are never the same.
- **State.** Records filed under different states do not merge on a coordinate.
- **Chains.** An identical name found all over the country needs the same
  address, not just the same pincode, to merge on a stacked point.

Together these split 1,593 v1 facilities back apart. Clusters over 8 records
fall from 12 to 5, all five now one facility registered many times, and clusters
mixing public-health tiers fall from 67 to 22.

The cost is real and visible: a PMGSY row named only `bedded hospital`, 42 m from
Shaheed Hospital, was absorbed in v1 and is its own row in v2.

## Facility ids

v1 numbered clusters by position, so any rebuild renumbered everything. v2
inherits: a cluster keeps a v1 id when it holds most of that id's records.
315,637 of 323,359 ids are unchanged, 7,722 now point at another id, and 1,988
ids are new (the split-off parts). `uid_crosswalk` has every mapping.

## Other fields

- **Pincode** 10.5% → 89.1%. Every NHA address ends in one.
- **Ownership known** 85.3% → 96.5%. Public tiers and the PHC/CHC lists are
  government by construction. A bare "Private" becomes `PRIVATE_UNSPECIFIED`
  instead of for-profit, which is what the source actually says.
- **Specialties** decoded for 20,771 facilities. The codebook is in
  `reference/specialty_codes.csv` with the evidence for each row.
- **Type.** 396 records of privately owned "general hospitals" are no longer
  typed as district or sub-district hospitals.

## Review: what exists, and what it is not

A model reviewer labeled 390 stratified pairs as `match` / `no` / `unsure`. It
saw names, types, districts, addresses and distance, in shuffled order, and was
not told what the matcher had decided or which rule a pair came from. Its labels
are in `eda/er_review_labels_v2.csv`.

**First pass, on the build as it stood before the review-driven guards:**

| bucket | pairs | judged match | judged no | unsure | agreement |
|---|---:|---:|---:|---:|---:|
| accept: R0_SAME_ID | 25 | 25 | 0 | 0 | 100% |
| accept: R1_PHONE | 25 | 24 | 1 | 0 | 96% |
| accept: R2_SAME_POINT | 25 | 23 | 1 | 1 | 96% |
| accept: R3_GEO_NAME | 25 | 20 | 4 | 1 | 83% |
| accept: R4_GEO_LOOSE | 25 | 18 | 5 | 2 | 78% |
| accept: R5_GEO_GENERIC | 25 | 25 | 0 | 0 | 100% |
| accept: R6_GEO_MEDIUM | 25 | 22 | 0 | 3 | 100% |
| accept: R7_NAME_DIST | 25 | 22 | 1 | 2 | 96% |
| accept: R8_PIN_NAME | 25 | 23 | 1 | 1 | 96% |
| accept: R9_IDENTICAL_STRONG | 25 | 24 | 1 | 0 | 96% |
| accept: R10_IDENTICAL_MEDIUM | 25 | 22 | 1 | 2 | 96% |
| reject: near_miss | 60 | 21 | 32 | 7 | 60% |
| reject: same_source_close | 30 | 10 | 19 | 1 | 66% |
| reject: type_veto | 25 | 1 | 23 | 1 | 96% |

Of the accepted pairs it could decide, 248 of 263 (94%) were judged a match. The
weak rules were R3 and R4, where a shared place name carried a pair across
different kinds of facility. The reject rows say what the conservatism costs:
about 40% of near-misses and a third of close same-source pairs are probably
real duplicates that stay separate. Totals still lean high.

**What it led to.** The 15 disagreements fell into the classes listed under
"Found by the review pass" above, each then counted across all accepted pairs
(277 blood-bank merges, 185 government/private, 199 wellness/CHC, 64 cross-state)
before anything was changed.

**After the guards**, scoring every labeled pair against the build
(`eda/review_stats.py`): of the 89 pairs judged `no`, 19 were in one facility
before and 2 are now. Of the 280 judged `match`, 253 were merged before and 245 now.

**Read these figures for what they are.**

- The labels are a model's, not a person's. 25 pairs per rule puts roughly ±20
  points on each row.
- The first-pass table is the only unbiased figure here, and it describes a
  build that has since been changed.
- The after-figures are a regression check on pairs that were used to choose the
  guards. They cannot be quoted as precision.
- The sample is redrawn on every build. Of the current 390 pairs only 43 carry a
  label. Filling in the `label` column of `eda/er_review_sample_v2.csv` by hand
  is still the one thing that turns any of this into a measurement.

## What is still NOT established

- **No human has labeled a pair.**
- **Two known false merges remain** from the labeled set: two THORRUR sub-centres
  with identical names at one coordinate, and a government hospital merged with a
  differently named hospital whose ownership no source states.
- **District assignment for split and abolished districts is approximate**
  (1,686 records), and NHA's own codes are taken as given where nothing
  contradicts them. NHA files 206 Guwahati facilities under Kamrup rather than
  Kamrup Metro.
- **Coverage is uneven.** NHA has no rows for 168 LGD districts, among them
  Jaipur, Kota, Dehradun and Dharmapuri, and nine rows for all of Odisha.
- **Some of those districts are not empty in NHA, they are filed elsewhere.**
  Found on 2026-12-16 while linking the CAG rosters (`eda/cag/load.py`,
  `FILED_UNDER`): NHA has no rows coded to Baloda Bazar, Kanker or Dantewada.
  30 of Baloda Bazar's CHCs and PHCs turn up under Balod, and 50 of Kanker's and
  Dantewada's under Bastar. v2 takes the source's code, so those rows carry the
  wrong district. Not yet checked for other states.
- **A hospital's ownership is no longer inherited from its blood bank.** Where
  the registry was the only source that stated it, the hospital row is now
  `UNKNOWN` (Christian Hospital, Bissamcuttack is one).
