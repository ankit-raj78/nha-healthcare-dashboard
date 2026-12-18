#!/usr/bin/env python
"""
Field-level harmonization added in v2. Nothing here matches records to each
other (that is resolve.py) or touches districts (that is lgd.py).

  pincode      NHA carries no pincode column, but every NHA address ends in one.
  specialties  Two code systems decode to one vocabulary. The codebook is in
               reference/specialty_codes.csv, with the evidence for every row:
               most HBP 1.0 codes are derived from the NHA file itself, whose
               M*/S* flag columns line up exactly with its specialty text.
  ownership    A bare 'Private' says nothing about profit status, so it no
               longer becomes PRIVATE_FOR_PROFIT. Ownership missing from a
               source is filled only where the facility tier settles it.
  type         A privately owned 'general hospital' is not a district hospital.
"""

import csv
import os
import re
from collections import Counter

import homogenize as H

_HERE = os.path.dirname(os.path.abspath(__file__))
SPECIALTY_CSV = os.path.join(_HERE, "reference", "specialty_codes.csv")

# ---------------------------------------------------------------- pincode
# Six digits, first digit 1-8 (India Post has no 0xxxxx or 9xxxxx delivery PINs),
# not embedded in a longer run of digits such as a phone number.
_PIN = re.compile(r"(?<!\d)[1-8]\d{5}(?!\d)")


def extract_pincode(text):
    """The last valid PIN code in an address, or None."""
    if text is None or text != text:  # None or NaN
        return None
    hits = _PIN.findall(str(text))
    return hits[-1] if hits else None


# ------------------------------------------------------------- specialties
def _load_codebook(path=SPECIALTY_CSV):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


CODEBOOK = _load_codebook()
_NAME = {(r["code_system"], r["code"]): r["specialty"] for r in CODEBOOK}
# NHA writes specialties out in words; map each label back to its code.
_NHA_LABEL = {
    r["nha_label"].upper(): r["code"]
    for r in CODEBOOK
    if r["code_system"] == "PMJAY_MS" and r["nha_label"]
}
# Split on commas that are not inside parentheses: one NHA label contains a comma-free
# parenthetical today, but the guard keeps a future '(a, b)' label in one piece.
_SPLIT = re.compile(r"[,;|](?![^()]*\))")


def _code_order(code):
    m = re.fullmatch(r"([A-Z])(\d+)", code)
    return (m.group(1), int(m.group(2))) if m else (code, 0)


def parse_specialty_codes(raw, code_system):
    """Normalize a source's specialty string to a sorted list of known codes.

    Tokens that are not in the codebook are dropped, never guessed at.
    """
    if raw is None or raw != raw or not code_system:
        return []
    out = set()
    for tok in _SPLIT.split(str(raw)):
        t = tok.strip().upper()
        if not t:
            continue
        if (code_system, t) in _NAME:
            out.add(t)
        elif code_system == "PMJAY_MS" and t in _NHA_LABEL:
            out.add(_NHA_LABEL[t])
    return sorted(out, key=_code_order)


def specialty_names(codes, code_system):
    """Decode codes to the shared specialty vocabulary, order preserved."""
    seen, out = set(), []
    for c in codes:
        name = _NAME.get((code_system, c))
        if name and name not in seen:
            seen.add(name)
            out.append(name)
    return out


# --------------------------------------------------------------- ownership
OWNERSHIPS = [
    "GOVERNMENT",
    "PRIVATE_FOR_PROFIT",
    "PRIVATE_NOT_FOR_PROFIT",
    "PRIVATE_UNSPECIFIED",
    "PPP",
    "UNKNOWN",
]
_EXPLICIT_PROFIT = re.compile(r"FOR\s*PROFIT|CORPORATE")
# Tiers that exist only in the public system.
_PUBLIC_TIERS = {"SUB_CENTRE", "PHC", "CHC", "SUB_DISTRICT_HOSPITAL"}
# NIN is an inventory of public facilities, but its 'Others' and bed-band types
# are dominated by private hospitals (eda/NIN/PROFILE.md). Only its named public
# tiers are trusted to mean government.
_NIN_PUBLIC_TYPE = re.compile(
    r"COMMUNITY HEALTH|DISTRICT HOSPITAL|CIVIL HOSPITAL|REFERRAL HOSPITAL"
)
_PRIVATE = {"PRIVATE_FOR_PROFIT", "PRIVATE_NOT_FOR_PROFIT", "PRIVATE_UNSPECIFIED"}


def classify_ownership(raw):
    """homogenize.classify_ownership, except bare 'Private' stays unspecified."""
    canon = H.classify_ownership(raw)
    if canon == "PRIVATE_FOR_PROFIT" and not _EXPLICIT_PROFIT.search(H._up(raw)):
        return "PRIVATE_UNSPECIFIED"
    return canon


def infer_ownership(ownership, facility_type, source_dataset, type_raw=None):
    """Fill a missing ownership where the tier or the source list settles it.

    Returns (ownership, evidence). A stated ownership is never overridden.
    """
    if ownership and ownership != "UNKNOWN":
        return ownership, "source"
    # The PHC and CHC files are government facility lists by construction.
    if source_dataset in ("PHC", "CHC"):
        return "GOVERNMENT", "source_rule"
    if facility_type in _PUBLIC_TIERS:
        return "GOVERNMENT", "type_rule"
    if source_dataset == "NIN" and _NIN_PUBLIC_TYPE.search(H._up(type_raw)):
        return "GOVERNMENT", "source_rule"
    return "UNKNOWN", "none"


def sector(ownership):
    """GOVERNMENT, PRIVATE or PPP; None where the ownership is not known."""
    if ownership in _PRIVATE:
        return "PRIVATE"
    return ownership if ownership in ("GOVERNMENT", "PPP") else None


_sector = sector


def cluster_ownership(values):
    """One ownership for a facility whose source records may disagree.

    The sector (government / private / PPP) is decided by majority. Within the
    private sector a stated profit status outranks a bare 'private'.
    """
    vals = [v for v in values if _sector(v)]
    if not vals:
        return "UNKNOWN"
    sector = Counter(_sector(v) for v in vals).most_common(1)[0][0]
    if sector != "PRIVATE":
        return sector
    specific = [
        v for v in vals if v in ("PRIVATE_FOR_PROFIT", "PRIVATE_NOT_FOR_PROFIT")
    ]
    return Counter(specific).most_common(1)[0][0] if specific else "PRIVATE_UNSPECIFIED"


# -------------------------------------------------------------------- type
# CDAC_BB is the blood-bank registry: every row is a blood bank or a storage unit.
# A sixth of its rows are named only after the host hospital, and the name-first
# type rules read those as hospitals and colleges, which then merged with the host.
_REGISTRY_TYPES = {"CDAC_BB": ("BLOOD_BANK", "BLOOD_STORAGE_UNIT")}


def registry_type(source_dataset, type_raw):
    """The type a single-purpose registry fixes for its rows, or None."""
    allowed = _REGISTRY_TYPES.get(source_dataset)
    if not allowed:
        return None
    raw = H._up(type_raw).replace(" ", "_")
    return raw if raw in allowed else allowed[0]


_ADDR_NOISE = re.compile(r"[^A-Z0-9]+")


def address_key(text):
    """An address reduced to its letters and digits, for exact comparison only."""
    if text is None or text != text:
        return None
    return _ADDR_NOISE.sub("", str(text).upper()) or None


def refine_type(type_canon, ownership):
    """District and sub-district hospitals are public tiers. The name rules send
    every 'GENERAL HOSPITAL' there, which swept in several hundred private ones."""
    if (
        type_canon in ("DISTRICT_HOSPITAL", "SUB_DISTRICT_HOSPITAL")
        and ownership in _PRIVATE
    ):
        return "HOSPITAL"
    return type_canon
