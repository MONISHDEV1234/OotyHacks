"""The API surface is the contract: compare OpenAPI with the committed snapshot, and check that every
endpoint listed in frontend/frontendDocs/04-data-contract.md exists. Update after an agreed contract change with:
    OOTY_UPDATE_OPENAPI=1 pytest backend/tests/contract/test_openapi.py"""

import json
import os
import re
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import create_app
from tests.conftest import make_settings

SNAP = Path(__file__).parent / "openapi.json"
CONTRACT_DOC = Path(__file__).parents[3] / "frontend" / "frontendDocs" / "04-data-contract.md"


def _spec(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, n_obs=20))) as c:
        return c.get("/openapi.json").json()


def _norm(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path)


def test_openapi_matches_snapshot(tmp_path):
    spec = _spec(tmp_path)
    if os.environ.get("OOTY_UPDATE_OPENAPI") == "1" or not SNAP.exists():
        SNAP.write_text(json.dumps(spec, indent=1, sort_keys=True) + "\n")
    want = json.loads(SNAP.read_text())
    assert spec["paths"].keys() == want["paths"].keys(), "endpoints changed: agree with FE-2, then update snapshot"
    assert spec == want, "OpenAPI changed: agree with FE-2 (RULES § 2), regenerate TS types, update the snapshot"


def test_every_documented_endpoint_exists(tmp_path):
    spec = _spec(tmp_path)
    have = {(m.upper(), _norm(p)) for p, ops in spec["paths"].items() for m in ops}
    have.add(("GET", "/api/analyze/{}/events"))  # SSE routes are excluded from the schema
    have.add(("GET", "/api/jobs/{}/events"))
    doc = CONTRACT_DOC.read_text()
    listed = {(m, _norm(p)) for m, p in re.findall(r"`(GET|POST|PATCH|DELETE) (/api/[^` ?]*)", doc)}
    missing = sorted(listed - have)
    assert not missing, f"documented in frontend/frontendDocs/04 but not served: {missing}"
