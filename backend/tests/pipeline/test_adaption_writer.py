"""The Adaption steps: only made-up, checked rows leave the laptop, and nothing is spent without a clear yes."""

import io
import json
import tarfile
from types import SimpleNamespace as NS

import pytest
import yaml

from ooty_data.explain import check
from ooty_data.sources import adaption_writer as adaption
from ooty_data.sources.base import RunOptions


def test_rows_are_true_and_leave_out_the_sealed_species():
    made, names = adaption.rows(400), adaption.known_names()
    assert made == adaption.rows(400)  # fixed seed
    assert {r["facts"]["outcome"].split()[0] for r in made} == {"known", "unfamiliar", "ambiguous", "noise"}
    assert all(check(json.loads(r["completion"])["text"], r["facts"], names) == [] for r in made)
    sealed = set()
    for f in ("audio", "photo"):
        cfg = yaml.safe_load((adaption.ROOT / "backend" / "config" / f"{f}.yaml").read_text())
        sealed |= {k.replace("_", " ") for g in ("val_unknown", "test_unknown") for k in cfg[g]}
    assert sealed and not sealed & {n.lower() for n in names}


def test_a_reworded_row_is_kept_only_if_still_true():
    r, names = adaption.rows(1)[0], adaption.known_names()
    assert adaption.usable(r["prompt"], r["completion"], names)
    assert not adaption.usable(r["prompt"] + " Be creative.", r["completion"], names)
    assert not adaption.usable(
        r["prompt"], json.dumps({"text": "A tiger, surely 100% certain, was here at night."}), names
    )
    assert not adaption.usable(r["prompt"], "not json", names)


class Fake:
    """Stands in for the Adaption client and writes down what would have cost credits."""

    def __init__(self):
        self.spent, self.sent, self.quote = [], {}, 40.0
        self.datasets = NS(
            upload_file=self.upload, adapt=self.adapt, download=self.download, wait_for_completion=lambda i: None,
            get_status=lambda i: NS(status="succeeded", progress=None),
        )  # fmt: skip
        self.autoscientist = NS(
            list_models=lambda: NS(models=[NS(id=adaption.BASE)]), create=self.create,
            get=lambda i: NS(status="succeeded", iterations_completed=3, max_iterations=3, best_win_rate=0.7),
            with_streaming_response=NS(download=self.weights),
        )  # fmt: skip

    def upload(self, path, name, **kw):
        self.sent[name] = [json.loads(x) for x in path.read_text().splitlines()]
        return NS(dataset_id=f"ds_{name}")

    def adapt(self, dataset_id, estimate=False, **kw):
        if not estimate:
            self.spent.append("adapt")
        return NS(estimated_credits_consumed=self.quote, estimated_minutes=5.0, run_id="run_1")

    def download(self, i, file_format):
        rows = [dict(r) for r in self.sent["vana-writer-rows"]]
        rows[0]["completion"] = json.dumps({"text": "Definitely a new species, seen by 12 people."})
        return NS(read=lambda: "\n".join(json.dumps(r) for r in rows).encode())

    def create(self, **kw):
        self.spent.append("train")
        return NS(id="exp_1", model=kw["model"])

    def weights(self, run):
        b = io.BytesIO()
        with tarfile.open(fileobj=b, mode="w:gz") as t:
            t.addfile(tarfile.TarInfo("adapter_config.json"))

        class Got:
            def __enter__(self):
                return NS(stream_to_file=lambda f: f.write_bytes(b.getvalue()))

            def __exit__(self, *a):
                pass

        return Got()


@pytest.fixture
def go(tmp_path, monkeypatch):
    fake = Fake()
    monkeypatch.setattr(adaption, "_client", lambda: fake)
    cfg = NS(data_dir=tmp_path / "data", models_dir=tmp_path / "models", has_env=lambda k: True)

    def run(stage, *a, limit=1000, **k):
        return adaption.run_stage(cfg, stage, RunOptions(limit=limit), *a, **k)

    return NS(run=run, fake=fake, folder=tmp_path / "data" / "bronze" / "adaption_writer", models=tmp_path / "models")


def test_nothing_is_spent_without_a_yes(go):
    go.run("prepare")
    go.run("estimate")
    assert go.fake.spent == []
    with pytest.raises(RuntimeError, match="--max-credits"):
        go.run("adapt")
    with pytest.raises(RuntimeError, match="above"):
        go.run("adapt", 39)
    with pytest.raises(RuntimeError, match="confirm-training"):
        go.run("train")
    assert go.fake.spent == []


def test_whole_path(go):
    go.run("prepare")
    go.run("adapt", 40)
    with pytest.raises(RuntimeError, match="already started"):
        go.run("adapt", 40)
    go.run("collect")
    s = json.loads((go.folder / "state.json").read_text())
    assert (s["adapted_rows"], s["adapted_passed"], s["train_rows"]) == (1000, 999, 1000)
    go.run("train", confirm_training=True)
    with pytest.raises(RuntimeError, match="already started"):
        go.run("train", confirm_training=True)
    go.run("fetch")
    assert go.fake.spent == ["adapt", "train"]
    assert (go.models / "vana-writer" / "adapter_config.json").exists()
    held = {json.loads(x)["prompt"] for x in (go.folder / "heldout.jsonl").read_text().splitlines()}
    assert len(held) == 100
    assert all(r["synthetic"] for rows in go.fake.sent.values() for r in rows)  # RULES § 1.9
    assert not held & {r["prompt"] for rows in go.fake.sent.values() for r in rows}
    assert "Definitely" not in (go.folder / "train.jsonl").read_text()  # the false rewording was dropped


def test_too_few_rows_are_not_trained_on(go):
    go.run("prepare", limit=50)
    with pytest.raises(RuntimeError, match="1000 or more"):
        go.run("train", confirm_training=True)
    assert go.fake.spent == []
