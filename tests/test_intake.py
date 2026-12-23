from __future__ import annotations

import pandas as pd

from ooty_ml.intake import adapted_is_better, grouped_species_split, read_labels, score_heldout


def test_read_labels_normalises_columns(tmp_path):
    pd.DataFrame({"path": ["a/x1.jpg", "b/x2.wav"], "species": ["Fence Lizard", "gaur"], "group_id": ["s1", ""]}) \
        .to_csv(tmp_path / "labels.csv", index=False)
    lab = read_labels(tmp_path)
    assert lab.file_name.tolist() == ["x1.jpg", "x2.wav"]
    assert lab.species_key.tolist() == ["fence_lizard", "gaur"]
    assert lab.group_id.tolist() == ["s1", "x2.wav"]  # missing group -> the file itself


def test_split_keeps_groups_together_and_holds_out_every_species():
    rows = [{"file_name": f"{sp}{g}{i}", "species_key": sp, "group_id": f"{sp}-g{g}"}
            for sp in ("a", "b", "c") for g in range(4) for i in range(3)]
    rows += [{"file_name": "solo", "species_key": "d", "group_id": "only"}]
    lab = pd.DataFrame(rows)
    lab["role"] = grouped_species_split(lab, 0.25, seed=0)
    assert lab.groupby("group_id").role.nunique().max() == 1  # a site/recordist never on both sides
    for sp, g in lab.groupby("species_key"):
        assert (g.role == "heldout").any(), sp
    assert (lab[lab.species_key == "d"].role == "heldout").all()  # one group: cannot adapt
    assert (lab.role == "adapt").sum() == 3 * 3  # ceil(0.25 * 4) = 1 group of 3 files per species


def test_score_and_keep_if_better():
    base = {"a", "b"}
    m1 = pd.DataFrame({"species_key": ["a", "b", "n", "n"], "closest_known": ["a", "b", "a", "b"],
                       "bucket": ["known", "known", "unfamiliar_biological", "unfamiliar_biological"]})
    m2 = m1.assign(closest_known=["a", "b", "n", "n"], bucket="known")
    r1, r2 = score_heldout(m1, base), score_heldout(m2, base)
    assert r1["new_correct_and_known"] == 0 and r2["new_correct_and_known"] == 1
    assert adapted_is_better(r1, r2)[0]
    worse = m2.assign(closest_known=["b", "b", "n", "n"])  # learns new species but breaks a base one
    assert not adapted_is_better(r1, score_heldout(worse, base))[0]
