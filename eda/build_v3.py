#!/usr/bin/env python
"""
Build facilities_v3: v2, with the public tiers matched across sources.

Against the CAG audit counts v2 over-counts the public tiers two to three times
wherever more than one source lists them (Chhattisgarh: 776 PHCs audited, 1,997
listed). v2 expects two sources to place one facility within about 150 m of each
other, and on these tiers they are hundreds of metres to kilometres apart.

    public tiers  PHCs, CHCs, sub-district and district hospitals and medical
                  colleges are paired one-to-one across sources inside a district
                  and tier (eda/public_tier.py): on the same place name, on a
                  spelling of it, or, for a row with no place name, on being
                  each other's nearest
    positions     where a facility's points disagree it takes one reported point,
                  not their midpoint
    facility ids  inherited from v2. Every v3 id is a v2 id, and uid_crosswalk
                  maps each v2 id that merged into another

This is the v2 pipeline with one more pass after v2's own matching, so it only
ever joins v2 facilities and never splits one. eda/05_V3_CHECKLIST.md lists what
it addresses and what it does not.

Reads db/facilities_v0.duckdb and, for the ids only, db/facilities_v2.duckdb.
Writes db/facilities_v3.duckdb and eda/er_review_sample_v3.csv. v2 is left
untouched, and is still the build the map, the agent and the dashboard read.

Run:  .venv/bin/python eda/build_v3.py
      .venv/bin/python eda/benchmark.py v3
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_v2 import build  # noqa: E402

if __name__ == "__main__":
    build("v3")
