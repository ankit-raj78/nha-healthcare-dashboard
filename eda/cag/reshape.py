"""Rows of cells -> records: which rows are data, what a cell says, and what a
merged label means at a page break. Pure functions; no PDF, no database.

A `Spec` says where a table is and what its columns mean. `select` picks the
data rows, `to_long` unpivots them to one row per value, and `check_totals`
compares the rows with the total the report prints, where it prints one.
"""

import re
from collections import namedtuple
from dataclasses import dataclass, field

Record = namedtuple(
    "Record", "page serial district block name cells period", defaults=("",)
)

MISSING = {
    "",
    "-",
    "--",
    "---",
    "–",
    "—",
    "na",
    "n.a.",
    "n.a",
    "nil",
    "nill",
    "n/a",
    "not applicable",
    "#",
    "*",
    "$",
    "@",
}  # a lone footnote mark stands where a value would be
YES = {"yes", "y", "available", "√", "✓", "✔", "functional"}
NO = {
    "no",
    "n",
    "not available",
    "×",
    "x",
    "✗",
    "✘",
    "non functional",
    "non-functional",
}
_HEADERISH = re.compile(r"^(sl|s|sr)\.?\s*(no|n)\.?$|^district", re.I)


@dataclass
class Spec:
    """One table. Column numbers are positions in a data row, from 0.

    id           our id for the table, e.g. 'CG-A2.2'
    pages        first and last PDF page (1-based, as a PDF viewer counts them)
    level        FACILITY or DISTRICT — what one row of the table is
    entity_type  DISTRICT_HOSPITAL, CHC, PHC, MEDICAL_COLLEGE, ... or DISTRICT
    ncols        cells in a data row; rows of any other shape are headers
    key          column holding the serial number; a data row has an integer there
    name         column holding the facility (or district) name
    district     column holding the district; None when `name` is the district
    block        column holding the block, if any
    carry        columns that are merged down rows and continue over page breaks
    cols         column -> indicator. A ':yn' or ':text' suffix sets the kind;
                 otherwise '_pct' names are decimals and the rest whole numbers
    total        regex for the total row's label, if the table prints a total
    expect       number of data rows the report says there are, if it says
    stack        column naming what the row measures (a cadre, a post); its text
                 becomes the first part of the indicator, so one facility can
                 take several rows
    period_col   column holding the year a row is for; without one, every value
                 takes the table's `as_of`
    wide         for a table with the facilities across the top: each facility's
                 name, district and first column. `cols` then counts from
                 `wide_fixed`, the number of label columns on the left
    district_of  district for each facility name, where the table prints only names
    section      (number of cells, column): a row of that shape names the facility
                 that the data rows below it belong to
    stack_map    renames a stacked label, e.g. {'ss': 'sanctioned'}
    prefix       text put before every indicator of the table

    An indicator written 'a|b:np' reads a cell such as '68 (65)' as two values.
    """

    id: str
    report: str
    label: str
    pages: tuple
    level: str
    entity_type: str
    ncols: int
    cols: dict
    name: int = None
    key: int = None
    district: int = None
    block: int = None
    carry: tuple = ()
    total: str = None
    expect: int = None
    title: str = ""
    para: str = ""
    as_of: str = ""
    name_fmt: str = "{name}"
    district_const: str = ""
    note: str = ""
    skip: tuple = field(
        default_factory=tuple
    )  # regexes: a name matching any is not an entity
    stack: int = None  # column whose text prefixes the indicator (a cadre)
    period_col: int = None  # column holding the year a row is for
    wide: tuple = ()  # ((name, district, first column), ...)
    wide_fixed: int = 0  # leading label columns in a wide table
    district_of: dict = field(
        default_factory=dict
    )  # name -> district, where the table gives none
    section: tuple = ()  # (cells, column): a row naming the facility below it
    stack_map: dict = field(
        default_factory=dict
    )  # label slug -> the word to use in the indicator
    prefix: str = ""  # put before every indicator of the table
    sample_types: tuple = ()  # audit-list types a SAMPLED table's rows may be


# ----------------------------------------------------------------- values


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")


def kind_of(indicator):
    """'beds.required' int · 'x.vacancy_pct' num · 'opd.ent:yn' yes/no · 'remarks:text' text."""
    indicator = indicator.split("@", 1)[0]
    if ":" in indicator:
        return indicator.rsplit(":", 1)[1]
    return (
        "num"
        if indicator.endswith(
            ("_pct", "_ratio", "_rate", "_avg", "_per_surgeon", "_per_doctor")
        )
        else "int"
    )


def code_of(indicator):
    indicator = indicator.split("@", 1)[0]
    return indicator.rsplit(":", 1)[0] if ":" in indicator else indicator


def parse_pair(text):
    """'68 (65)' -> ((68, 65), ok); '45(--)' -> ((45, None), ok)."""
    m = re.fullmatch(r"\s*([^()]*?)\s*\(\s*([^()]*?)\s*\)\s*", text or "")
    if not m:
        v, ok = parse_value(text, "num")
        return (v, None), ok
    a, ok_a = parse_value(m.group(1), "num")
    b, ok_b = parse_value(m.group(2), "num")
    return (a, b), ok_a and ok_b


def cell_values(text, indicator):
    """[(indicator code, value, ok), ...] for one cell — two entries for an 'np' column."""
    kind = kind_of(indicator)
    if kind != "np":
        v, ok = parse_value(text, kind)
        return [(code_of(indicator), v, ok)]
    (a, b), ok = parse_pair(text)
    first, second = code_of(indicator).split("|")
    return [(first, a, ok), (second, b, ok)]


def period_of(indicator):
    """The year a column is for, written 'indicator@2016-17'; '' if it has none."""
    return indicator.split("@", 1)[1] if "@" in indicator else ""


def parse_value(text, kind):
    """(value, ok). ok is False only when the cell holds something the kind
    cannot be: a missing-value mark is (None, True)."""
    t = " ".join((text or "").split())
    if kind == "text":
        return t, True
    low = t.lower().rstrip(".").strip() if kind == "yn" else t.lower()
    if kind == "yn":
        if low in YES:
            return 1, True
        if low in NO:
            return 0, True
        return (None, True) if low in MISSING else (None, False)
    if low in MISSING:
        return None, True
    s = t.replace(",", "").replace("%", "").replace("₹", "").replace("`", "")
    s = re.sub(r"\(\s*-\s*\)", "-", s)
    s = re.sub(r"\(\s*\+\s*\)", "", s)
    s = re.sub(r"\s+", "", s)  # a narrow cell wraps '-117' as '- 117'
    s = s.replace("−", "-").replace("–", "-")
    if s.startswith("+"):
        s = s[1:]
    if not re.fullmatch(r"-?\d+(\.\d+)?", s):
        return None, False
    v = float(s)
    return (int(v) if v == int(v) and "." not in s else v), True


# ------------------------------------------------------------------- rows


def _is_int(text):
    return bool(re.fullmatch(r"\d+\.?", (text or "").strip()))


def _is_total(spec, cells):
    if not spec.total:
        return False
    labels = [
        c for i, c in enumerate(cells) if i not in spec.cols or len(cells) != spec.ncols
    ]
    return any(re.search(spec.total, c or "", re.I) for c in labels[:4])


def _numbers_the_columns(cells):
    """'1 | 2 | 3 | 4 (3-2)': the row under the header that numbers the columns."""
    heads = [re.match(r"\s*(\d+)\s*(\(.*\))?\s*$", c or "") for c in cells]
    return (
        len(cells) >= 3
        and all(heads)
        and [int(m.group(1)) for m in heads[:3]] == [1, 2, 3]
    )


def _is_data(spec, cells):
    if len(cells) != spec.ncols or _numbers_the_columns(cells):
        return False
    if spec.key is not None:
        return _is_int(cells[spec.key])
    shift = spec.wide[0][2] - spec.wide_fixed if spec.wide else 0
    parsed = [
        (v, ok)
        for i, ind in spec.cols.items()
        if kind_of(ind) != "text"
        for _, v, ok in cell_values(cells[i + shift], ind)[:1]
    ]
    if not parsed:
        return True
    # a header fails everywhere; a data row may hold 'NA' beside its numbers, and
    # may hold one cell that cannot be read, which is reported rather than dropped
    good = sum(1 for v, ok in parsed if ok and v is not None)
    bad = sum(1 for v, ok in parsed if not ok)
    return good >= 1 and bad <= good


def select(spec, pages):
    """(records, total_rows, problems) for a table given [(pdf_page, rows), ...].

    A `carry` column is a label merged down several rows. Where its cell box
    starts above the first data row of a page, the cell has run into the header
    and holds no label of its own: the previous record's label carries over.
    """
    records, totals, problems = [], [], []
    last = {}
    section = ""
    for page, rows in pages:
        data = [
            r for r in rows if _is_data(spec, r.cells) and not _is_total(spec, r.cells)
        ]
        first_top = min((r.top for r in data), default=None)
        for r in rows:
            if _is_total(spec, r.cells):
                totals.append(r)
                continue
            if (
                spec.section
                and len(r.cells) == spec.section[0]
                and r.cells[spec.section[1]].strip()
            ):
                section = " ".join(r.cells[spec.section[1]].split())
                continue
            if not _is_data(spec, r.cells):
                continue
            cells = list(r.cells)
            for c in spec.carry:
                into_header = r.boxes[c][1] < first_top - 2.0
                if (into_header or not cells[c].strip()) and c in last:
                    cells[c] = last[c]
                elif into_header and _HEADERISH.search(cells[c]):
                    cells[c] = ""
                last[c] = cells[c]
            serial = cells[spec.key].strip().rstrip(".") if spec.key is not None else ""
            period = (
                " ".join(cells[spec.period_col].split())
                if spec.period_col is not None
                else ""
            )
            block = cells[spec.block].strip() if spec.block is not None else ""
            if spec.wide:
                width = max(spec.cols) - spec.wide_fixed + 1
                entities = [
                    (n, d, cells[: spec.wide_fixed] + cells[c : c + width])
                    for n, d, c in spec.wide
                ]
            else:
                name = (
                    " ".join(cells[spec.name].split())
                    if spec.name is not None
                    else section
                )
                district = (
                    " ".join(cells[spec.district].split())
                    if spec.district is not None
                    else spec.district_of.get(name, spec.district_const)
                )
                entities = [(name, district, cells)]
            for name, district, ecells in entities:
                if any(re.search(p, name, re.I) for p in spec.skip):
                    continue
                for i, ind in spec.cols.items():
                    if not all(ok for _, _, ok in cell_values(ecells[i], ind)):
                        problems.append(
                            (
                                spec.id,
                                page,
                                serial or period or name,
                                code_of(ind),
                                ecells[i],
                            )
                        )
                records.append(
                    Record(page, serial, district, block, name, ecells, period)
                )
    return records, totals, problems


# ------------------------------------------------------------------- long


def to_long(spec, records):
    out = []
    for r in records:
        stack = (
            ()
            if spec.stack is None
            else (spec.stack if isinstance(spec.stack, tuple) else (spec.stack,))
        )
        labels = [spec.stack_map.get(slug(r.cells[c]), slug(r.cells[c])) for c in stack]
        for i, ind in spec.cols.items():
            for code, value, _ in cell_values(r.cells[i], ind):
                out.append(
                    {
                        "table_id": spec.id,
                        "pdf_page": r.page,
                        "serial": r.serial,
                        "district_printed": r.district,
                        "block_printed": r.block,
                        "name_printed": r.name,
                        "period": period_of(ind) or r.period or spec.as_of,
                        "indicator": spec.prefix
                        + ".".join(labels + ([code] if code else [])),
                        "value": value,
                        "value_text": " ".join(r.cells[i].split()),
                    }
                )
    return out


# ----------------------------------------------------------------- totals


def check_totals(spec, records, totals):
    """Sum of the rows against the printed total, for every count column. A
    percentage or ratio is not a sum and is left out. The total row may merge
    its label cells, so its value cells are aligned from the right."""
    if not totals or spec.wide:
        return []
    cells = totals[-1].cells
    shift = spec.ncols - len(cells)
    out = []
    for i, ind in sorted(spec.cols.items()):
        if kind_of(ind) != "int" or i - shift < 0:
            continue
        printed, ok = parse_value(cells[i - shift], "int")
        if not ok or printed is None:
            continue
        s = sum(
            v
            for v in (parse_value(r.cells[i], "int")[0] for r in records)
            if v is not None
        )
        out.append(
            {
                "table_id": spec.id,
                "indicator": code_of(ind),
                "sum_of_rows": s,
                "printed_total": printed,
                "agrees": s == printed,
            }
        )
    return out
