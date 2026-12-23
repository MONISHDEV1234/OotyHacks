"""RULES § 7.3: a model's numbers say which code, settings and seed made them, and whether the code was edited."""

import json
import subprocess

from api.schemas import ModelCard
from ooty_data.core.runrecord import git_state, model_record
from ooty_models.export import cards

GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]


def _repo(path):
    path.mkdir()
    subprocess.run([*GIT, "init", "-q"], cwd=path, check=True)
    (path / "a.py").write_text("x = 1\n")
    subprocess.run([*GIT, "add", "a.py"], cwd=path, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", "one"], cwd=path, check=True)
    return path


def test_git_state_clean_dirty_and_outside_git(tmp_path):
    repo = _repo(tmp_path / "repo")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    assert git_state(repo) == {"git_commit": head, "git_dirty": False}
    (repo / "notes.txt").write_text("untracked files don't count\n")
    assert git_state(repo)["git_dirty"] is False
    (repo / "a.py").write_text("x = 2\n")
    assert git_state(repo) == {"git_commit": head, "git_dirty": True}
    (tmp_path / "plain").mkdir()
    assert git_state(tmp_path / "plain") == {"git_commit": None, "git_dirty": None}


def test_model_record_shape(tmp_path):
    repo = _repo(tmp_path / "repo")
    r = model_record({"seed": 2026, "b": 1, "a": 2}, repo, manifest_sha256="m")
    assert list(r) == ["at", "git_commit", "git_dirty", "config_sha256", "manifest_sha256", "seed"]
    assert r["seed"] == 2026 and r["git_dirty"] is False and r["manifest_sha256"] == "m"
    assert r["config_sha256"] == model_record({"a": 2, "b": 1, "seed": 2026}, repo)["config_sha256"]  # key order


def _known(size_key):
    return {
        size_key: 40,
        "best_guess_right": 0.9,
        "best_guess_right_95ci": [0.8, 0.95],
        "right_when_named": 0.95,
        "right_when_named_95ci": [0.85, 0.99],
        "buckets": {"known": 0.7},
    }


def _write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj))


def test_cards_carry_the_run_that_made_them(tmp_path):
    data = tmp_path / "data"
    new = {
        "at": "2026-12-23T10:00:00+00:00",
        "git_commit": "abc",
        "git_dirty": False,
        "config_sha256": "c",
        "seed": 2026,
    }
    old = {"at": "2026-12-20T10:00:00+00:00", "git_commit": "def", "uncommitted_changes": True, "config_sha256": "g"}
    trap = {
        "known": _known("photos"),
        "unknown": {"wrongly_named": 0.1, "photos": 20},
        "empty": {"rejected": 0.8, "photos": 30},
    }
    _write(
        data / "photo" / "metrics.json",
        {"final": {"camera_traps": trap, "nilgiri_photos": {"known": _known("photos")}}, "record": {**new, "x": 1}},
    )
    sound = {
        "known": _known("recordings"),
        "unknown": {"wrongly_named": 0.2, "recordings": 10},
        "noise": {"rejected": 0.9, "recordings": 12},
    }
    _write(data / "audio" / "metrics.json", {"test": sound})  # written before records existed
    loss = {"recall": 0.6, "real_losses": 5.0, "precision": 0.5, "flagged": 6.0}
    ghost = {"presence": {"accuracy": 0.8}, "accuracy_95ci": [0.7, 0.9], "loss_first_to_last": loss}
    _write(
        data / "gold" / "ghost" / "metrics.json",
        {"model": ghost, "simple_rules": {"seen": {"presence": {"accuracy": 0.6}}}, "record": {**old, "seed": 7}},
    )
    _write(data / "gold" / "ghost" / "cleaning_report.json", {"reference_occupancy": {"rows_out": 100}})

    got = {c["id"]: c for c in cards(tmp_path)}
    assert got["photo"]["made_by"] == new  # only the agreed keys are copied
    assert got["audio"]["made_by"] is None
    assert got["ghost"]["made_by"] == {
        **{k: old[k] for k in ("at", "git_commit", "config_sha256")},
        "seed": 7,
        "git_dirty": True,
    }
    for c in got.values():
        ModelCard.model_validate(c)
