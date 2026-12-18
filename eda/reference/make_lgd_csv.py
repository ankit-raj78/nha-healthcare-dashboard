#!/usr/bin/env python
"""
One-off converter: the LGD 'All Districts of India' download -> lgd_districts.csv.

The download from lgdirectory.gov.in is named *.xls but is SpreadsheetML (XML).
Cells left empty are skipped in the XML and the next cell carries ss:Index, so a
naive cell-by-cell read shifts columns on any row with a blank.

    .venv/bin/python eda/reference/make_lgd_csv.py <download.xls>
"""

import csv
import os
import sys
import xml.etree.ElementTree as ET

SS = "urn:schemas-microsoft-com:office:spreadsheet"
COLS = [
    "state_code",
    "state_name",
    "district_code",
    "district_name",
    "census2001_code",
    "census2011_code",
]


def read_rows(path):
    for row in ET.parse(path).getroot().iter(f"{{{SS}}}Row"):
        out = []
        for cell in row.findall(f"{{{SS}}}Cell"):
            idx = cell.get(f"{{{SS}}}Index")
            if idx:
                out += [None] * (int(idx) - 1 - len(out))
            data = cell.find(f"{{{SS}}}Data")
            out.append(data.text.strip() if data is not None and data.text else None)
        yield out


def main(src):
    dst = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lgd_districts.csv")
    n = 0
    with open(dst, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        for r in read_rows(src):
            if not r or not (r[0] or "").isdigit():  # title, header and footer rows
                continue
            r = (r + [None] * 7)[:7]
            w.writerow(r[1:])
            n += 1
    print(f"wrote {n} districts -> {dst}")


if __name__ == "__main__":
    main(sys.argv[1])
