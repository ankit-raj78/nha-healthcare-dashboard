import pandas as pd

import review_stats as S


def _review(rows):
    return pd.DataFrame(rows, columns=["review_bucket", "label", "uid_a", "uid_b"])


def _labels(rows):
    return pd.DataFrame(rows, columns=["uid_a", "uid_b", "model_label", "model_note"])


def test_accepted_bucket_agreement_is_the_share_judged_a_match():
    review = _review(
        [
            ("accept:R2", "", "a1", "b1"),
            ("accept:R2", "", "a2", "b2"),
            ("accept:R2", "", "a3", "b3"),
        ]
    )
    labels = _labels(
        [("a1", "b1", "match", ""), ("a2", "b2", "match", ""), ("a3", "b3", "no", "")]
    )
    row = S.summarize(review, labels).set_index("review_bucket").loc["accept:R2"]
    assert (row["n"], row["match"], row["no"]) == (3, 2, 1)
    assert round(row["agree_pct"], 1) == 66.7


def test_rejected_bucket_agreement_is_the_share_judged_not_a_match():
    review = _review(
        [("reject:near_miss", "", "a1", "b1"), ("reject:near_miss", "", "a2", "b2")]
    )
    labels = _labels([("a1", "b1", "no", ""), ("a2", "b2", "match", "")])
    row = S.summarize(review, labels).set_index("review_bucket").loc["reject:near_miss"]
    assert row["agree_pct"] == 50.0


def test_unsure_pairs_are_counted_but_left_out_of_the_percentage():
    review = _review([("accept:R2", "", "a1", "b1"), ("accept:R2", "", "a2", "b2")])
    labels = _labels([("a1", "b1", "match", ""), ("a2", "b2", "unsure", "")])
    row = S.summarize(review, labels).set_index("review_bucket").loc["accept:R2"]
    assert row["unsure"] == 1 and row["agree_pct"] == 100.0


def test_a_human_label_overrides_the_model_label_for_that_pair():
    review = _review([("accept:R2", "no", "a1", "b1")])
    labels = _labels([("a1", "b1", "match", "")])
    row = S.summarize(review, labels).iloc[0]
    assert row["no"] == 1 and row["match"] == 0
    assert row["human_labelled"] == 1


def test_unlabelled_pairs_are_reported_not_guessed():
    review = _review([("accept:R2", "", "a1", "b1"), ("accept:R2", "", "a2", "b2")])
    labels = _labels([("a1", "b1", "match", "")])
    row = S.summarize(review, labels).iloc[0]
    assert row["unlabelled"] == 1 and row["n"] == 2


# ------------------------------------------ labelled pairs against a later build
def test_labelled_pairs_are_scored_against_the_facilities_of_the_current_build():
    labels = _labels(
        [
            ("a1", "b1", "match", ""),
            ("a2", "b2", "match", ""),
            ("a3", "b3", "no", ""),
            ("a4", "b4", "no", ""),
            ("a5", "b5", "unsure", ""),
        ]
    )
    facility_of = {
        "a1": "F1",
        "b1": "F1",  # a match, merged: right
        "a2": "F2",
        "b2": "F3",  # a match, kept apart: a missed merge
        "a3": "F4",
        "b3": "F4",  # not a match, merged: a false merge
        "a4": "F5",
        "b4": "F6",  # not a match, kept apart: right
        "a5": "F7",
        "b5": "F7",
    }
    out = S.against_build(labels, facility_of).set_index("model_label")
    assert (out.loc["match", "pairs"], out.loc["match", "merged_now"]) == (2, 1)
    assert (out.loc["no", "pairs"], out.loc["no", "merged_now"]) == (2, 1)
    assert out.loc["unsure", "pairs"] == 1
