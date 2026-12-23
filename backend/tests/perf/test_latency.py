"""Latency at event scale (backend/backendDocs/09 § 3). Not in the default run: `make perf`.

Builds a 20k-observation gold app from the stub world without media (media cost is measured separately), then
scales observations.parquet to 100k rows inside DuckDB (copies with new ids) for the list-query target, which
keeps peak memory near 0.9 GB instead of ~4.4 GB for a native 100k build."""

import gzip
import statistics
import time
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from tests.conftest import make_settings, wait_ready

pytestmark = pytest.mark.perf
N_OBS = 20_000
RUNS = 50
REPORT: list[str] = []


def build_app(out: Path, n: int) -> None:
    from ooty_data.gold.assemble import assemble
    from ooty_data.gold.build import write_app
    from ooty_data.io import write_json
    from ooty_models_stub.bundle import world_bundle
    from ooty_models_stub.world import generate

    w = generate(2026, n, 20_000)
    b = world_bundle(w, out / "media", render=False)
    counts = write_app(out / "app", assemble(b), w.species, b.nearby_records)
    write_json(out / "app" / "manifest.json", {"ml_registry_hash": f"perf{n}", "row_counts": counts})


def scale_observations(app: Path, factor: int) -> int:
    src = app / "observations.parquet"
    tmp = app / "observations.scaled.parquet"
    con = duckdb.connect()
    con.execute(
        f"""COPY (
            SELECT * REPLACE (CASE WHEN k = 0 THEN id ELSE id || '_x' || k END AS id)
            FROM read_parquet('{src}'), range({factor}) t(k) ORDER BY recorded_at
        ) TO '{tmp}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 10000)"""
    )
    n = con.execute(f"SELECT COUNT(*) FROM read_parquet('{tmp}')").fetchone()[0]
    con.close()
    tmp.replace(src)
    return n


def measure(c, url: str, runs: int = RUNS):
    t = time.perf_counter()
    r = c.get(url)
    cold = (time.perf_counter() - t) * 1000
    assert r.status_code == 200, (url, r.status_code)
    times = []
    for _ in range(runs):
        t = time.perf_counter()
        c.get(url)
        times.append((time.perf_counter() - t) * 1000)
    times.sort()
    p95 = times[int(0.95 * (len(times) - 1))]
    REPORT.append(f"{url:<58} cold {cold:7.1f} ms  p50 {statistics.median(times):6.1f}  p95 {p95:6.1f}")
    return cold, p95, r


@pytest.fixture(scope="module")
def gold(tmp_path_factory):
    root = tmp_path_factory.mktemp("perf")
    build_app(root, N_OBS)
    return root


def _client(root: Path, tmp: Path):
    s = make_settings(tmp, api_mode="gold", log_level="WARNING")
    s.paths.gold_app, s.paths.media = root / "app", root / "media"
    return TestClient(create_app(s))


def test_latency_20k(gold, tmp_path):
    with _client(gold, tmp_path) as c:
        wait_ready(c, 60)
        oid = c.get("/api/observations?limit=1").json()["items"][0]["id"]
        _, p95, _ = measure(c, f"/api/observations/{oid}")
        assert p95 <= 40
        _, p95, r = measure(c, "/api/map")
        size = len(gzip.compress(r.content))
        REPORT.append(f"  /api/map: {len(r.json()['id'])} points, {size / 2**20:.2f} MB gzip")
        assert p95 <= 30 and size <= 1.2 * 2**20
        for url in ("/api/overview", "/api/clusters"):
            assert measure(c, url)[1] <= 80


def test_list_latency_100k(gold, tmp_path):
    n = scale_observations(gold / "app", 5)
    REPORT.append(f"observations scaled to {n} rows")
    with _client(gold, tmp_path) as c:
        wait_ready(c, 60)
        worst_cold, worst_warm = 0.0, 0.0
        for q in (
            "",
            "?sort=priority",
            "?bucket=unfamiliar",
            "?modality=image&missing=audio",
            "?conflict=true",
            "?sort=confidence&conf_min=0.8",
            "?q=sambar",
            "?site=site_S03&sort=priority",
        ):
            cold, p95, r = measure(c, f"/api/observations{q}", runs=20)
            cur = r.json()["next_cursor"]
            if cur:
                sep = "&" if q else "?"
                _, p95b, _ = measure(c, f"/api/observations{q}{sep}cursor={cur}", runs=20)
                p95 = max(p95, p95b)
            worst_cold, worst_warm = max(worst_cold, cold), max(worst_warm, p95)
        REPORT.append(f"  worst list: cold {worst_cold:.1f} ms, warm p95 {worst_warm:.1f} ms")
        assert worst_cold <= 300 and worst_warm <= 100


def test_zz_print_report(capsys):
    with capsys.disabled():
        print("\n" + "\n".join(REPORT))
