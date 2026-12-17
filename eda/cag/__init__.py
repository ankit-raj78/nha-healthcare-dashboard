"""CAG performance-audit tables, extracted and tied to the facility list.

    lattice.py   read a ruled PDF table into rows of cells (merged cells included)
    specs.py     one entry per appendix: where it is and what its columns mean
    extract.py   PDFs -> eda/reference/cag/*.csv, with the checks each table allows
    link.py      audit entities -> facility_uid (facilities) or LGD code (districts)
    load.py      the CSVs -> cag_* tables and views in the facility database
"""
