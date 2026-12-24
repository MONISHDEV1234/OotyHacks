"""The API surface is the contract: compare OpenAPI with the committed snapshot. Update after an agreed change with:
OOTY_UPDATE_OPENAPI=1 pytest backend/tests/contract/test_openapi.py"""

import json
import os
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import create_app
from tests.conftest import make_settings

SNAP = Path(__file__).parent / "openapi.json"


def _spec(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, n_obs=20))) as c:
        return c.get("/openapi.json").json()


def test_openapi_matches_snapshot(tmp_path):
    spec = _spec(tmp_path)
    if os.environ.get("OOTY_UPDATE_OPENAPI") == "1" or not SNAP.exists():
        SNAP.write_text(json.dumps(spec, indent=1, sort_keys=True) + "\n")
    want = json.loads(SNAP.read_text())
    assert spec["paths"].keys() == want["paths"].keys(), "endpoints changed: agree with FE-2, then update snapshot"
    assert spec == want, "OpenAPI changed: agree with FE-2, regenerate TS types, update the snapshot"
