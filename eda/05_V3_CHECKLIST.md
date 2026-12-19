# v3 checklist: public-tier matching

`db/facilities_v3.duckdb`, built by `eda/build_v3.py` beside v2. v2 is untouched
and is still the build the map, the agent and the dashboard read. Nothing reads
v3 yet.

**Status, 2026-12-17: built.** Every item below is done. v3 removes roughly half
of the measured over-count on the public tiers. It does not remove all of it;
"What is left" says why.

## Why v3

v2 was checked only against pairs its own matcher had considered. Checked
against the CAG audit counts, the public tiers are over-counted two to three
times wherever more than one source lists them. The cause is one assumption:
that two sources place the same facility within about 150 m of each other. They
do not. Of 11,303 record pairs from different sources that share a name found
once in each source in that district and tier, v2 merged 40%: 99% of those
within 150 m, 33% between 150 m and 1.5 km, 3% beyond 1.5 km.

v3 covers PHCs, CHCs, sub-district hospitals, district hospitals and medical
colleges. Inside one district and one tier it matches the facilities v2 built
one-to-one across sources (`eda/public_tier.py`).

## Results

| Measure | v2 | v3 |
|---|---:|---:|
| Facilities | 317,625 | 308,852 |
| Chhattisgarh PHCs (audited 776) | 1,997 | 1,488 |
| Chhattisgarh CHCs (audited 172) | 455 | 310 |
| Chhattisgarh district hospitals (audited 23) | 78 | 50 |
| Odisha CHCs (audited 382) | 673 | 472 |
| Dhamtari district PHCs (audited 24) | 76 | 54 |
| PHCs nationally | 51,645 | 44,986 |
| CHCs nationally | 13,556 | 10,567 |
| Name-identified pairs merged | 40% | 82% |
| CAG-named facilities linked to exactly one list row, of 1,172 | 576 | 828 |
| CAG-named facilities linked to two or more | 443 | 193 |

`.venv/bin/python eda/benchmark.py` reprints the audited counts and the
name-identified pairs for any build.

## Addressed

Planned before the build:

- [x] **1. One facility, two sources, more than 150 m apart.** A PHC is named
  after its village, a one-word name, and v2 lets a one-word name merge only
  within 150 m. *v3:* `R11_PUBLIC_NAME`, 4,657 pairs. The same place name, found
  once per source in the district and tier, is one facility up to 20 km apart,
  or at any distance when one of the points is unusable.
- [x] **2. Spelling variants.** KACHANA and KACHNA are one place written twice.
  *v3:* `R12_PUBLIC_SPELLING`, 573 pairs. Near-equal names merge within 3 km;
  names of nine letters or more that differ by a letter or two merge on the name.
  Names are compared word by word, so a shared prefix ("Amdavad Municipal
  Corporation Ranip" / "... Vasna") does not count as a shared name.
- [x] **3. Rows with no place name.** 61% of the PHC file is named only "primary
  health center", and the PHC and CHC files carry no village or address. *v3:*
  `R13_PUBLIC_NEAREST`, 2,744 pairs. A nameless row joins a same-tier facility
  of another source when the two are each other's nearest, within 2.5 km, and
  the runner-up is at least twice as far. On 1,592 rows whose partner is known
  from a unique shared name, the pairs this rule accepts were right 98% of the
  time.
- [x] **4. Labels read as place names.** "primery health center", "comunity
  health centre" and "sub swasth centre" left PRIMERY, COMUNITY and SWASTH as
  the place. *v3:* a word close to a facility word, in English or Hindi, is not
  a place.
- [x] **5. PMGSY keeps the place in its village column.** *v3:* the village
  names a PMGSY row that has no place name of its own.
- [x] **6. A merged facility sat at a midpoint nobody reported.** *v3:* where a
  facility's points are more than 1.5 km apart it takes one reported point: one
  inside its district before one outside, then the one nearest the others, then
  the more reliable source. 719 facilities.
- [x] **7. The build never compared itself with an outside count.** *v3:*
  `eda/benchmark.py`: the list against the CAG counts, the PHCs against the PHC
  file, and the share of name-identified pairs that merged.
- [x] **8. v2 and its facility ids must not move.** *v3:* a separate database
  and `exports/v3/`. All 308,852 v3 ids are v2 ids; `uid_crosswalk` maps the
  8,773 v2 ids that merged into another; no v2 facility is split. Rebuilding v2
  with the changed scripts gives a database identical to the one on disk, table
  for table.

Found by reading v3's own output, and added:

- [x] **9. One source listing a facility twice.** NHA registers "PHC KUKREL" and
  "PRIMARY HEALTH CENTER KUKREL" 600 m apart. *v3:* `R14_PUBLIC_SAME_SOURCE`,
  799 pairs: one source, the same name in full, two good points within 3 km,
  and that source uses the name exactly twice in the district.
- [x] **10. Rows typed as a public tier whose own name says otherwise.** "SUB
  CENTER PIYALA PHC SEEKRI" and "AYUSH CENTER AYURVED PHC HIRRI" were typed as
  PHCs because the name contains "PHC". *v3:* 1,861 such rows are typed
  sub-centre or AYUSH, and none of them can join a real PHC.
- [x] **11. A CHC became a "hospital" when a record calling it one joined it.**
  v2 ranks HOSPITAL above CHC, so the CHC file's own "Govt Community Hospital
  Tumgaon" out-typed three sources that say CHC. *v3:* the tier wins. 225 v2
  facilities typed HOSPITAL are CHCs again.
- [x] **12. A merged facility took an odd variant as its name.** "csc darbha"
  named a CHC that three sources call Darbha, and "primery health center" named
  PHC Dugli. *v3:* the facility takes the place name most of its records use.
- [x] **13. Words the cleaned name hides.** `name_core` keeps the place and
  drops one- and two-letter words, NEW and OLD, and words common across the
  corpus. Those are often what tells two facilities apart: "I.D.H, Puri" is the
  infectious diseases hospital, not the district hospital; Ranip and New Ranip
  are two wards; Jarve B and Jarve K are two villages; a railway health unit is
  not the town's PHC. The first build merged Puri's two hospitals, and the CAG
  link check caught it. *v3:* the full name is read again, and each such case is
  a guard with a test named for it in `tests/test_public_tier.py`.

## Evidence that the new merges are right

None of this is a human label, and none of it is a precision figure.

- **Read by a model, not blind.** 25 sampled pairs per new rule were read with
  names and distances, on the first build and again on the last. The first
  reading of R14 found different villages named "sub swasth centre" merged and
  units told apart by a letter merged; items 4, 10 and 13 are the result. On the
  last build all 100 pairs read as one facility, with R13's unverifiable by
  name since one side has none.
- **Pincode agreement,** which no v3 rule uses. Where both records carry a
  pincode it is the same on 65% of R11 pairs, 63% of R12, 65% of R13 and 77% of
  R14, and agrees to three digits on 91 to 98%. v2's own cross-source rules
  score 59 to 71% and 90 to 96%.
- **CAG names.** A facility the CAG names should match one row of the list. It
  did for 576 of 1,172 in v2 and does for 828 in v3. Two that v2 linked are not
  linked in v3, both because the merged row carries another spelling of the
  name.
- **Tiers.** No v3 rule joined facilities of different tiers. The count of
  clusters mixing tiers reads 35 against v2's 22 because item 10 exposes 13 v2
  merges of a PHC with a row named as its sub-centre.

`eda/er_review_sample_v3.csv` holds 25 pairs for each of the four new rules with
an empty `label` column.

## What is left

Chhattisgarh still lists 1,488 PHCs against 776 audited. 447 are confirmed by
two or more sources. Of the rest:

- **403 are one source's row with no place name**, 394 of them from the PHC
  file. Nationally about 15,400 such PHC and CHC rows remain. For 13,800 the
  nearest named facility of that tier is more than 2.5 km away or absent, and
  location alone cannot say which facility they are. In states NHA does not
  cover (Odisha, West Bengal, Tamil Nadu) these rows are the only listing and
  are not duplicates at all. `name_core = ''` and `n_sources = 1` finds them.
- **564 are one source's named row**: 395 NHA, 141 PM-JAY. Short spelling
  variants with no usable point (SANKARA / SANKRA), NHA listing a PHC twice with
  one coordinate in another state, and names too far apart to be called the
  same.
- **74 hold a row named as a sub-centre or AYUSH unit** next to a PHC row.

Not addressed in v3, listed so that none is mistaken for fixed:

- **Coverage.** Sub-centres come only from NHA, so Tamil Nadu, Odisha and West
  Bengal have almost none (Odisha: 6,688 audited, 4 listed). NHA has no rows for
  West Bengal and nine for Odisha, so their private sector is missing. No
  matching rule can add a facility that no source lists.
- **Tamil Nadu "district hospitals": 300 listed, 32 audited.** A typing problem,
  not a matching one. Most are government hospitals listed by town name; only 2
  of the 300 have "district" or "headquarters" in the name.
- **Wellness centres** against the PHC or sub-centre each one used to be.
- **Hospitals named without their tier** that no tiered record has joined.
- **Districts NHA files under a neighbour** (Baloda Bazar under Balod).
- **Human labels.** No person has labelled a pair. The CAG comparison measures
  missed merges; it cannot measure false ones.
