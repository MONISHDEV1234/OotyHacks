"""Adaption texts: what we send, what we refuse, and that nothing is sent or paid for without approval."""

import json
from types import SimpleNamespace

import pytest

from ooty_data.core.config import Config
from ooty_data.gold import explain as X
from ooty_data.gold.build import build_gold
from ooty_data.io import read_json, read_parquet
from ooty_data.sources import adaption as A
from ooty_models_stub.export import export

KNOWN = {
    "bucket": "known",
    "result": X.RESULT["known"],
    "evidence": "one sound recording",
    "species": "Wild boar",
    "confidence": "91%",
    "band": "high",
    "place": "The Nilgiris",
    "height": "2020 m",
    "warnings": ["range_anomaly"],
    "next_step": "Ask a person to check this result before it is used",
}
UNFAMILIAR = {
    "bucket": "unfamiliar",
    "result": X.RESULT["unfamiliar"],
    "evidence": "one sound recording",
    "closest_known": "Muntjac",
    "warnings": [],
    "next_step": "Ask an expert to look at the evidence",
}
AMBIGUOUS = {
    "bucket": "ambiguous",
    "result": X.RESULT["ambiguous"],
    "evidence": "one photo",
    "candidates": ["Nilgiri langur", "Bonnet macaque"],
    "warnings": [],
    "next_step": "To decide, we need a clearer photo",
}
NAMES = ["Wild boar", "Muntjac", "Nilgiri langur", "Bonnet macaque", "Sambar", "Roe deer"]
GOOD = {
    "known": "One sound recording from The Nilgiris, at 2020 m, matches Wild boar with 91% (high) confidence. The"
    " height is outside the usual range for this species. Please ask a person to check this result before it is used.",
    "unfamiliar": "This sound recording does not match any species the system knows. The closest known species is"
    " Muntjac, but it is not a match. Ask an expert to look at the evidence.",
    "ambiguous": "We are not sure which species is in this photo. It could be Nilgiri langur or Bonnet macaque. To"
    " decide, we need a clearer photo.",
}


def test_grounded_texts_pass():
    assert X.check_en(GOOD["known"], KNOWN, NAMES) == []
    assert X.check_en(GOOD["unfamiliar"], UNFAMILIAR, NAMES) == []
    assert X.check_en(GOOD["ambiguous"], AMBIGUOUS, NAMES) == []


@pytest.mark.parametrize(
    "facts, old, new, reason",
    [
        (KNOWN, "91%", "95%", "number not in the facts"),
        (KNOWN, "2020 m", "2100 m", "number not in the facts"),
        (KNOWN, "Wild boar", "Sambar", "species not in the facts"),
        (KNOWN, "this species", "this leopard", "animal not in the facts"),
        (KNOWN, "The Nilgiris", "Mudumalai", "place not in the facts"),
        (KNOWN, "(high)", "(high) and confirmed", "claims too much"),
        (KNOWN, "this species.", "this nocturnal species.", "outside knowledge"),
        (
            KNOWN,
            "this species.",
            "this species. It is a shy animal with a loud call.",
            "words outside the facts: loud, shy",
        ),
        (KNOWN, "this species.", "this species. We found two.", "amount in words: two"),
        (KNOWN, "The height is outside the usual range for this species. ", "", "warning left out"),
        (KNOWN, "with 91% (high) confidence", "with high confidence", "confidence missing"),
        (UNFAMILIAR, ", but it is not a match", "", "closest known species without"),
        (UNFAMILIAR, "Ask an expert", "It may be a new species. Ask an expert", "claims too much"),
        (
            AMBIGUOUS,
            "We are not sure which species is in this photo. It could be",
            "This is",
            "does not say we are unsure",
        ),
        (AMBIGUOUS, " or Bonnet macaque", "", "candidate missing"),
    ],
)
def test_ungrounded_texts_are_refused(facts, old, new, reason):
    text = GOOD[facts["bucket"]]
    assert old in text
    assert any(reason in r for r in X.check_en(text.replace(old, new), facts, NAMES))


def test_true_wording_from_the_first_real_batch_passes():
    text = (
        "We are not sure which species this is based on 1 photo. The candidates are Nilgiri langur or Bonnet macaque,"
    )
    text += " but neither can be confirmed. To decide, we need a clearer photo."
    assert X.check_en(text, AMBIGUOUS, NAMES) == []
    assert X.check_en(text.replace("1 photo", "1 animal"), AMBIGUOUS, NAMES)
    assert X.check_en(text.replace("neither can be confirmed", "one is confirmed"), AMBIGUOUS, NAMES)
    noise = {"bucket": "noise", "result": X.RESULT["noise"], "evidence": "one photo"}
    text = "The result is noise or a false trigger, with no animal found."
    assert X.check_en(text, noise, NAMES) == []
    assert X.check_en(text + " It does not match any species the system knows.", noise, NAMES)


def test_tamil_must_carry_the_same_names_and_numbers():
    f = {**KNOWN, "warnings": []}
    en = "One sound recording matches Wild boar with 91% confidence."
    ta = "ஒரு ஒலிப்பதிவு Wild boar உடன் 91% நம்பிக்கையுடன் பொருந்துகிறது. இதைச் சரிபார்க்கவும்."
    assert X.check_ta(ta, en, f) == []
    assert any("numbers differ" in r for r in X.check_ta(ta.replace("91", "19"), en, f))
    assert any("name lost" in r for r in X.check_ta(ta.replace("Wild boar", "காட்டுப்பன்றி"), en, f))
    assert any("English words" in r for r in X.check_ta(ta.replace("ஒரு ஒலிப்பதிவு", "recording"), en, f))
    assert any(
        "not a match" in r for r in X.check_ta(ta.replace("பொருந்துகிறது", "உள்ளது"), en + " It is not a match.", f)
    )


def test_facts_hide_places_that_are_blurred_or_unknown():
    base = {
        "fusion": {"bucket": "known", "top": [{"p": 0.905, "species": {"common": "Gaur", "key": "gaur"}}]},
        "audio": {},
        "site_id": "s1",
        "elevation_m": 1200.4,
        "ecology": {"flags": []},
    }
    f = X.facts(base, "Kodagu")
    assert (f["place"], f["height"], f["confidence"]) == ("Kodagu", "1200 m", "91%")
    assert "place" not in X.facts({**base, "location_blur_m": 27000}, "Kodagu")
    assert "place" not in X.facts({**base, "site_id": "site_upload"}, "Kodagu")


# ------------------------------------------------------------------ the whole path, with a stand-in for Adaption
def _write(f: dict) -> str:
    """A well-behaved writer: one plain sentence per fact."""
    what = f["evidence"].removeprefix("one ")
    s = {
        "known": f"The {what} matches {f.get('species')} with {f.get('confidence')} confidence.",
        "ambiguous": f"We are not sure which species this is. It could be {' or '.join(f.get('candidates') or [])}.",
        "unfamiliar": "This does not match any species the system knows.",
        "noise": "This is noise or a false trigger, and no animal was found.",
    }[f["bucket"]]
    return " ".join([s, *(X.WARNING[w] + "." for w in f.get("warnings") or [])])


class FakeDatasets:
    def __init__(self, folder, price=12.0):
        self.folder, self.price, self.calls = folder, price, []

    def upload_file(self, path, name):
        self.calls.append("upload")
        return SimpleNamespace(dataset_id="ds_1")

    def adapt(self, dataset_id, estimate=False, **kw):
        self.calls.append("estimate" if estimate else "start")
        assert kw["brand_controls"]["hallucination_mitigation"] is False
        assert not any(kw["recipe_specification"]["recipes"].values())
        return SimpleNamespace(
            run_id=None if estimate else "run_1", estimated_credits_consumed=self.price, estimated_minutes=3.0
        )

    def get_status(self, dataset_id):
        return SimpleNamespace(status="succeeded", progress=None, error_data=None)

    def download(self, dataset_id, file_format):
        rows = [json.loads(x) for x in (self.folder / "facts.jsonl").read_text().splitlines()]
        out = [{"original_prompt": r["prompt"], "enhanced_completion": _write(r["facts"])} for r in rows]
        out[0]["enhanced_completion"] += " A tiger was seen 3 times."  # one invented claim
        text = "".join(json.dumps(r) + "\n" for r in out)
        return SimpleNamespace(write_to_file=lambda p: p.write_text(text))

    def get_evaluation(self, dataset_id):
        q = {"score_before": 5.0, "score_after": 8.0}
        return SimpleNamespace(status="succeeded", quality=SimpleNamespace(model_dump=lambda exclude_none: q))


@pytest.fixture
def cfg(tmp_path):
    export(tmp_path / "data", seed=7, n_obs=40, n_background=120)
    build_gold(tmp_path / "data", render=False)
    return Config(tmp_path, tmp_path / "data", tmp_path / "models", {}, {})


def test_nothing_is_sent_or_paid_without_approval(cfg):
    folder = cfg.bronze_dir / "adaption" / "en-1"
    A.prepare(cfg, folder, "en", limit=10)
    sent = (folder / "input.jsonl").read_text()
    assert set(json.loads(sent.splitlines()[0])) == {"prompt", "completion"}
    assert "obs_" not in sent and "http" not in sent and "/media/" not in sent

    ds = FakeDatasets(folder)
    client = SimpleNamespace(datasets=ds)
    with pytest.raises(A.AdaptionStop, match="--approve"):
        A.upload(folder, client, False)
    with pytest.raises(A.AdaptionStop, match="'upload' first"):
        A.estimate(folder, client)
    A.upload(folder, client, True)
    with pytest.raises(A.AdaptionStop, match="spends credits"):
        A.start(folder, client, False, 100)
    with pytest.raises(A.AdaptionStop, match="spends credits"):
        A.start(folder, client, True, None)
    with pytest.raises(A.AdaptionStop, match="more than"):
        A.start(folder, client, True, 11)
    assert "start" not in ds.calls
    A.start(folder, client, True, 12)
    A.start(folder, client, True, 12)
    assert ds.calls.count("start") == 1 and ds.calls.count("upload") == 1  # a repeated command never pays twice


def test_checked_texts_reach_the_dashboard(cfg):
    folder = cfg.bronze_dir / "adaption" / "en-1"
    n = A.prepare(cfg, folder, "en")["rows"]
    client = SimpleNamespace(datasets=FakeDatasets(folder))
    A.upload(folder, client, True)
    A.start(folder, client, True, 50)
    assert A.collect(folder, client)["rows"] == n
    report = A.check(cfg)
    assert report["texts"]["en_accepted"] >= n - 3 and report["texts"]["en_refused"] >= 1
    assert (report["before"], report["after"]) == (0.5, 0.8)

    build_gold(cfg.data_dir, render=False)
    obs = [r["obs_json"] for r in read_parquet(cfg.gold_dir / "app" / "observations.parquet")]
    by_source = {s: [o for o in obs if o["explanation"]["source"] == s] for s in ("adaption", "template")}
    assert len(by_source["adaption"]) == report["shown"]["with_text"] and by_source["template"]
    assert all("tiger" not in o["explanation"]["en"] for o in obs)

    # a text written for other facts is never shown
    o = by_source["adaption"][0]
    p = cfg.gold_dir / "ml" / "explanations" / f"{o['id']}.json"
    p.write_text(json.dumps({**read_json(p), "facts_hash": "old"}))
    build_gold(cfg.data_dir, render=False)
    rows = read_parquet(cfg.gold_dir / "app" / "observations.parquet")
    assert next(r["obs_json"] for r in rows if r["id"] == o["id"])["explanation"]["source"] == "template"
