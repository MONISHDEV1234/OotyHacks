import os
import re
import shutil
import subprocess

import pytest

from api import schemas as S


def test_pulse(client):
    body = client.get("/api/pulse").json()
    sites = {s["id"] for s in client.get("/api/overview").json().get("sites", [])} or {p["site_id"] for p in body}
    assert {p["site_id"] for p in body} == sites
    for p in body:
        S.SitePulse.model_validate(p)
    one = body[0]["site_id"]
    assert [p["site_id"] for p in client.get(f"/api/pulse?site={one}").json()] == [one]
    assert client.get("/api/pulse?site=nope").status_code == 404


def test_candidates(client):
    r = client.get("/api/candidates")
    assert r.status_code == 200
    for c in r.json():
        S.CandidateTaxon.model_validate(c)


def _numbers_in_text(html: str) -> list[str]:
    html = re.sub(r"<style.*?</style>", " ", html, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", html)  # tags and their attributes (URLs) go
    return re.findall(r"\d+(?:\.\d+)?", text)


def _source_numbers(obj, out: set):
    if isinstance(obj, bool):
        return
    if isinstance(obj, int | float):
        for k in range(5):
            out.add(f"{round(float(obj), k):.{k}f}")
        out.add(str(obj))
    elif isinstance(obj, str):
        out.update(re.findall(r"\d+(?:\.\d+)?", obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            _source_numbers(v, out)
    elif isinstance(obj, list | tuple):
        for v in obj:
            _source_numbers(v, out)


@pytest.mark.parametrize("bucket", ["known", "unfamiliar", "ambiguous", "noise"])
def test_dossier_numbers_come_from_the_data(client, bucket):
    items = client.get(f"/api/observations?bucket={bucket}&limit=3").json()["items"]
    for it in items:
        obs = client.get(f"/api/observations/{it['id']}").json()
        r = client.get(f"/api/dossier/observation/{it['id']}")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
        src: set = set()
        _source_numbers(obs, src)
        _source_numbers(client.get("/api/health").json()["gold_version"], src)
        _source_numbers([s for s in client.app.state.store.sites() if s["id"] == obs["site_id"]], src)
        _source_numbers(client.app.state.store.licences([obs["id"]]), src)
        missing = [n for n in _numbers_in_text(r.text) if n not in src]
        assert not missing, f"{it['id']}: numbers not in source data: {missing}"
        if bucket in ("unfamiliar", "ambiguous") and obs["fusion"]["top"]:
            top = obs["fusion"]["top"][0]["species"]["common"]
            assert f"<th>{top}</th>" not in r.text  # never a species headline for these buckets
        assert "Licences of media shown" in r.text and "aud_" in r.text or "img_" in r.text


def test_dossier_cluster_probe_and_errors(client):
    cl = client.get("/api/clusters").json()[0]
    r = client.get(f"/api/dossier/cluster/{cl['id']}?lang=ta")
    assert r.status_code == 200 and 'lang="ta"' in r.text and "Tamil labels pending" in r.text
    assert f"{cl['priority']['score']}" in r.text
    assert client.get("/api/dossier/probe/prb_nope").status_code == 404
    assert client.get("/api/dossier/observation/nope").status_code == 404
    assert client.get("/api/dossier/sighting/x").status_code == 422
    assert client.get("/api/dossier/cluster/x?format=docx").status_code == 422
    html = client.get(f"/api/dossier/cluster/{cl['id']}").text
    assert "<script" not in html.lower()


def test_dossier_pdf_without_chromium_is_a_clear_501(client):
    s = client.app.state.settings
    old = s.chromium
    s.chromium = "/nonexistent/chromium"
    try:
        oid = client.get("/api/observations?limit=1").json()["items"][0]["id"]
        r = client.get(f"/api/dossier/observation/{oid}?format=pdf&lang=ta")
        assert r.status_code == 501 and r.json()["error"]["code"] == "pdf_unavailable"
    finally:
        s.chromium = old


def _chromium() -> str | None:
    """A Chromium that really starts: Ubuntu's chromium-browser can be a stub that only asks for a snap."""
    for name in (os.environ.get("OOTY_CHROMIUM"), "chromium", "google-chrome", "chromium-browser"):
        path = name and shutil.which(name)
        if path and subprocess.run([path, "--version"], capture_output=True, timeout=20, check=False).returncode == 0:
            return path
    return None


CHROMIUM = _chromium()


@pytest.mark.skipif(CHROMIUM is None, reason="no working Chromium")
def test_dossier_pdf_renders_and_caches(client):
    s = client.app.state.settings
    s.chromium = CHROMIUM
    oid = client.get("/api/observations?limit=1").json()["items"][0]["id"]
    r = client.get(f"/api/dossier/observation/{oid}?format=pdf")
    assert r.status_code == 200 and r.content[:5] == b"%PDF-"
    assert list((s.path(s.paths.cache) / "dossier").glob("*.pdf"))
