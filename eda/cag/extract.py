#!/usr/bin/env python
"""
Extract the CAG audit tables from the report PDFs into eda/reference/cag/.

    .venv/bin/python eda/cag/extract.py <folder holding the four PDFs>
    .venv/bin/python eda/cag/extract.py <folder> --raw     also dump every appendix, cell for cell

Writes (all regenerated; edit specs.py, not these):

    reports.csv        one row per report
    tables.csv         one row per curated table: where it is, what a row is, its printed header
    entities.csv       one row per district or facility the tables are about
    values.csv         one row per table, entity, period and indicator — the data
    totals_check.csv   sum of the rows against the total the report prints
    problems.csv       cells that could not be read as the kind their column holds
    raw/<report>/…     with --raw: every ruled table in every appendix, as printed

The PDFs are not in the repository; the CSVs are. Needs pdfplumber, which the
app itself does not (`pip install pdfplumber`).
"""

import csv
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cag import entities, lattice, reshape, specs  # noqa: E402

OUT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reference", "cag"
)


class Report:
    """A PDF with its parsed pages cached."""

    def __init__(self, key, folder):
        import pdfplumber

        self.key, self.meta = key, specs.REPORTS[key]
        self.path = os.path.join(folder, self.meta["file"])
        with open(self.path, "rb") as fh:
            self.sha256 = hashlib.sha256(fh.read()).hexdigest()
        if not self.sha256.startswith(self.meta["sha256_prefix"]):
            sys.exit(
                f"{self.meta['file']} is not the file these page numbers were written for "
                f"(sha256 {self.sha256[:16]}…, expected {self.meta['sha256_prefix']}…)"
            )
        self.pdf = pdfplumber.open(self.path)
        self._rows = {}

    def rows(self, page):
        if page not in self._rows:
            self._rows[page] = lattice.page_rows(self.pdf.pages[page - 1])
        return self._rows[page]

    def pages(self, first, last):
        return [(p, self.rows(p)) for p in range(first, last + 1)]


def write(name, rows, fields):
    path = os.path.join(OUT, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return path


def header_text(spec, pages):
    """The printed header of a table: every row on its first page above the data."""
    page, rows = pages[0]
    first = min((r.top for r in rows if reshape._is_data(spec, r.cells)), default=None)
    if first is None:
        return ""
    head = [r for r in rows if r.top < first]
    return " || ".join(" | ".join(c for c in r.cells) for r in head)


def curated(reports):
    tables, values, checks, problems = [], [], [], []
    builder, seen = entities.Builder(), {}
    for spec in specs.CURATED:
        rep = reports[spec.report]
        pages = rep.pages(*spec.pages)
        records, totals, probs = reshape.select(spec, pages)
        long = reshape.to_long(spec, records)
        for v in long:
            k = (spec.id, v["district_printed"], v["block_printed"], v["name_printed"])
            if k not in seen:
                seen[k] = builder.entity(spec, *k[1:])
            v["entity_id"] = seen[k]
            if v["indicator"] == "selected_for_audit" and v["value"] == 1:
                builder._put(seen[k], audited=True, sample_type="DH")
        tcheck = reshape.check_totals(spec, records, totals)
        off = rep.meta["printed_offset"]
        tables.append(
            {
                "table_id": spec.id,
                "report_id": rep.meta["report_id"],
                "state": rep.meta["state"],
                "label": spec.label,
                "title": spec.title,
                "paragraph": spec.para,
                "level": spec.level,
                "entity_type": spec.entity_type,
                "as_of": spec.as_of,
                "pdf_page_first": spec.pages[0],
                "pdf_page_last": spec.pages[1],
                "printed_page_first": spec.pages[0] - off,
                "printed_page_last": spec.pages[1] - off,
                "n_rows": len(records),
                "n_rows_expected": spec.expect or "",
                "n_entities": len({v["entity_id"] for v in long}),
                "n_indicators": len({v["indicator"] for v in long}),
                "n_values": len(long),
                "totals_agree": (
                    f"{sum(c['agrees'] for c in tcheck)}/{len(tcheck)}"
                    if tcheck
                    else ""
                ),
                "header_printed": header_text(spec, pages),
                "note": spec.note,
            }
        )
        values += long
        checks += tcheck
        problems += [
            dict(zip(("table_id", "pdf_page", "row", "indicator", "cell_text"), p))
            for p in probs
        ]
        flag = (
            ""
            if not spec.expect or spec.expect == len(records)
            else f"  <-- expected {spec.expect}"
        )
        agree = (
            f"totals {sum(c['agrees'] for c in tcheck)}/{len(tcheck)}"
            if tcheck
            else "no total row"
        )
        print(
            f"  {spec.id:<10} rows {len(records):>4}{flag}  values {len(long):>6}  {agree}"
            f"  unread {len(probs)}"
        )
    builder.mark_sample()
    ents = builder.rows()
    write("tables.csv", tables, list(tables[0]))
    write("entities.csv", ents, entities.FIELDS)
    write(
        "values.csv",
        values,
        [
            "table_id",
            "entity_id",
            "pdf_page",
            "serial",
            "district_printed",
            "block_printed",
            "name_printed",
            "period",
            "indicator",
            "value",
            "value_text",
        ],
    )
    write(
        "totals_check.csv",
        checks,
        ["table_id", "indicator", "sum_of_rows", "printed_total", "agrees"],
    )
    write(
        "problems.csv",
        problems,
        ["table_id", "pdf_page", "row", "indicator", "cell_text"],
    )
    kinds = {}
    for e in ents:
        kinds[(e["state"], e["entity_type"])] = (
            kinds.get((e["state"], e["entity_type"]), 0) + 1
        )
    print(
        "entities: "
        + " · ".join(f"{s[:2]} {t} {n}" for (s, t), n in sorted(kinds.items()))
    )
    return tables, values, checks, problems


def raw(reports):
    """Every ruled table in every appendix, one CSV per appendix, as printed."""
    for key, rep in reports.items():
        index = specs.APPENDIX_PAGES[key]
        labels = [k for k in index if k != "_end"]
        off = rep.meta["printed_offset"]
        for i, label in enumerate(labels):
            first = index[label]
            last = (index[labels[i + 1]] if i + 1 < len(labels) else index["_end"]) - 1
            out, width = [], 0
            for page, rows in rep.pages(first, last):
                for n, r in enumerate(rows, 1):
                    out.append(
                        [page, page - off, n] + [" ".join(c.split()) for c in r.cells]
                    )
                    width = max(width, len(r.cells))
            path = os.path.join(
                OUT, "raw", key, f"appendix_{label.replace('.', '_')}.csv"
            )
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh, lineterminator="\n")
                w.writerow(
                    ["pdf_page", "printed_page", "row"]
                    + [f"c{j + 1}" for j in range(width)]
                )
                w.writerows(out)
        print(f"  {key}: {len(labels)} appendices written to raw/{key}/")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    needed = {s.report for s in specs.CURATED} | (
        set(specs.REPORTS) if "--raw" in sys.argv else set()
    )
    reports = {k: Report(k, args[0]) for k in sorted(needed)}
    write(
        "reports.csv",
        [
            {
                "report_key": k,
                **{f: v for f, v in r.meta.items() if f != "sha256_prefix"},
                "sha256": r.sha256,
            }
            for k, r in reports.items()
        ],
        [
            "report_key",
            "report_id",
            "state",
            "file",
            "title",
            "report_no",
            "government",
            "audit_period",
            "printed_offset",
            "sha256",
        ],
    )
    print("curated tables")
    curated(reports)
    if "--raw" in sys.argv:
        print("raw appendices")
        raw(reports)


if __name__ == "__main__":
    main()
