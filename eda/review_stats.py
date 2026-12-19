#!/usr/bin/env python
"""
How often the matcher's decisions agree with the review labels, per rule.

    eda/er_review_sample_v2.csv   390 stratified pairs; `label` is for a human
                                  to fill in with match / no / unsure
    eda/er_review_labels_v2.csv   a first pass by an independent model reviewer
                                  (model_label), blinded to the matcher's decision

A human label, where present, overrides the model's for that pair. Until the
human column is filled in, the percentages below are agreement between two
automated judges. They show where the rules are weak; they are not a measured
precision, and the 25 pairs per rule put roughly +/-20 points on each figure.

Run:  .venv/bin/python eda/review_stats.py         v2
      .venv/bin/python eda/review_stats.py v3      eda/er_review_sample_v3.csv

The labels are keyed by the pair of records, not by the build, so the one labels
file serves every build. A pair from a rule that is new in v3 has no label yet.
"""

import os
import sys

import pandas as pd

EDA = os.path.dirname(os.path.abspath(__file__))
REVIEW_CSV = os.path.join(EDA, "er_review_sample_v2.csv")
LABELS_CSV = os.path.join(EDA, "er_review_labels_v2.csv")
VALID = {"match", "no", "unsure"}


def summarize(review, labels):
    r = review[["review_bucket", "label", "uid_a", "uid_b"]].merge(
        labels[["uid_a", "uid_b", "model_label"]], on=["uid_a", "uid_b"], how="left"
    )
    human = r["label"].fillna("").astype(str).str.strip().str.lower()
    model = r["model_label"].fillna("").astype(str).str.strip().str.lower()
    r["human"] = human.isin(VALID)
    r["final"] = human.where(r["human"], model).where(lambda s: s.isin(VALID), "")
    rows = []
    for bucket, g in r.groupby("review_bucket", sort=True):
        m, no, unsure = (
            int((g["final"] == k).sum()) for k in ("match", "no", "unsure")
        )
        agree = m if bucket.startswith("accept") else no
        rows.append(
            {
                "review_bucket": bucket,
                "n": len(g),
                "match": m,
                "no": no,
                "unsure": unsure,
                "unlabelled": int((g["final"] == "").sum()),
                "human_labelled": int(g["human"].sum()),
                "agree_pct": (
                    round(100 * agree / (m + no), 1) if m + no else float("nan")
                ),
            }
        )
    return pd.DataFrame(rows)


def against_build(labels, facility_of):
    """Score every labelled pair against a build: are its two records one facility?

    The stratified sample is redrawn whenever the rules change, so its buckets
    stop lining up with old labels. The labels themselves stay true, and this
    is how they keep working: a pair judged 'no' that a build merges is a false
    merge; a pair judged 'match' that it keeps apart is a missed one.
    """
    merged = [
        facility_of.get(a) is not None and facility_of.get(a) == facility_of.get(b)
        for a, b in zip(labels["uid_a"], labels["uid_b"])
    ]
    f = pd.DataFrame({"model_label": labels["model_label"].values, "merged": merged})
    return (
        f.groupby("model_label")["merged"]
        .agg(pairs="size", merged_now="sum")
        .reset_index()
        .astype({"merged_now": int})
    )


if __name__ == "__main__":
    version = sys.argv[1] if len(sys.argv) > 1 else "v2"
    review = pd.read_csv(
        os.path.join(EDA, f"er_review_sample_{version}.csv"),
        dtype=str,
        keep_default_na=False,
    )
    labels = (
        pd.read_csv(LABELS_CSV, dtype=str, keep_default_na=False)
        if os.path.exists(LABELS_CSV)
        else pd.DataFrame(columns=["uid_a", "uid_b", "model_label", "model_note"])
    )
    out = summarize(review, labels)
    print(out.to_string(index=False))
    acc = out[out["review_bucket"].str.startswith("accept")]
    print(
        f"\naccepted pairs judged a match: {acc['match'].sum()} of {acc['match'].sum() + acc['no'].sum()} decided "
        f"({acc['human_labelled'].sum()} of {acc['n'].sum()} labelled by a human)"
    )
    db = os.path.join(os.path.dirname(EDA), "db", f"facilities_{version}.duckdb")
    if os.path.exists(db) and len(labels):
        import duckdb

        con = duckdb.connect(db, read_only=True)
        fac = dict(
            con.execute(
                "SELECT record_uid, facility_uid FROM facility_source_record"
            ).fetchall()
        )
        con.close()
        print(f"\nevery labelled pair against the {version} build:")
        print(against_build(labels, fac).to_string(index=False))
