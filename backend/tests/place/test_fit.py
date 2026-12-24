"""The location check is chosen on the answers of the heads being served."""

import pandas as pd

from ooty_place.fit import model_answers, saved_answers


def test_a_retrained_head_does_not_meet_old_answers(tmp_path):
    for work in ("photo", "audio"):
        (tmp_path / "data" / work).mkdir(parents=True)
        (tmp_path / "data" / work / "head.npz").write_bytes(b"first")
    old = saved_answers(tmp_path, "val")
    old.parent.mkdir()
    pd.DataFrame({"named": ["sambar"]}).to_parquet(old)
    assert model_answers(tmp_path, "val").named.tolist() == ["sambar"]  # same heads: read, not run again
    (tmp_path / "data/audio/head.npz").write_bytes(b"second")
    assert saved_answers(tmp_path, "val") != old and not saved_answers(tmp_path, "val").exists()
