"""backend/backendDocs/03 § 5: the same checks for the stub and (when installed) the real ooty_models."""

import os
from pathlib import Path

import pytest

from ooty_models_stub.contract import run_checks
from ooty_models_stub.export import export


@pytest.fixture(scope="module")
def gold_ml(tmp_path_factory):
    root = tmp_path_factory.mktemp("contract") / "data"
    export(root, seed=2026, n_obs=120, n_background=100)
    return root / "gold" / "ml"


def test_stub_meets_the_contract(gold_ml, tmp_path, monkeypatch):
    import ooty_models_stub as mod

    monkeypatch.setenv("OOTY_STUB_SEED", "2026")
    monkeypatch.setenv("OOTY_STUB_N", "120")
    out = run_checks(mod.StubModels(), mod, "models", gold_ml, tmp_path / "work", device="cpu")
    names = [n for n, ok, _ in out if ok]
    assert {
        "interface",
        "load+ready",
        "analyze audio",
        "analyze image",
        "analyze rain",
        "discovery_register",
        "export validation",
    } <= set(names)
    detail = dict((n, d) for n, _, d in out)
    assert detail["analyze rain"].startswith("noise/")  # the stub's documented file-name rule


ROOT = Path(__file__).parents[3]
GOLD = Path(os.environ.get("OOTY_CONTRACT_GOLD_ML", ROOT / "data" / "gold" / "ml"))


@pytest.mark.skipif(not (GOLD / "results.parquet").exists(), reason="no export of the real models on this machine")
def test_real_models_meet_the_contract(tmp_path):
    import ooty_models as mod

    run_checks(
        mod.Models(),
        mod,
        os.environ.get("OOTY_MODELS_DIR", str(ROOT / "models")),
        GOLD,
        tmp_path / "work",
        device=os.environ.get("OOTY_DEVICE", "cuda"),
    )
