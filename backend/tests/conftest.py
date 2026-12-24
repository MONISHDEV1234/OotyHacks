import os
import socket
import time
from pathlib import Path

import pytest

os.environ.setdefault("OOTY_STUB_DELAY", "0")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Fail any test that opens a network connection (RULES § 8). Local sockets for asyncio are allowed."""
    real = socket.socket.connect

    def guarded(self, addr):
        host = addr[0] if isinstance(addr, tuple) else addr
        if isinstance(host, str) and host not in ("127.0.0.1", "localhost", "::1") and not host.startswith("/"):
            raise RuntimeError(f"network access in tests: {addr}")
        return real(self, addr)

    monkeypatch.setattr(socket.socket, "connect", guarded)


def make_settings(tmp: Path, n_obs: int = 120, render: bool = False, **kw):
    from api.settings import load_settings

    kw = {"api_mode": "fixtures", "models": "stub", "writer": {"enabled": False}, **kw}
    return load_settings(
        paths={
            "state_db": tmp / "state.sqlite",
            "fixtures_media": tmp / "media",
            "media": tmp / "media",
            "uploads": tmp / "uploads",
            "logs": tmp / "logs",
            "web_dist": tmp / "dist",
            "gold_app": tmp / "gold" / "app",
            "gold_ml": tmp / "gold" / "ml",
            "ghost": tmp / "gold" / "ghost",
            "intake_status": tmp / "review" / "intake_stages.json",
            "cache": tmp / "cache",
            "snapshot": tmp / "snapshot",
        },
        fixtures={"seed": 2026, "n_obs": n_obs, "render_media": render},
        **kw,
    )


def wait_ready(client, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        if client.get("/api/health").json()["models_ready"]:
            return
        time.sleep(0.05)
    raise AssertionError("models never became ready")


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from fastapi.testclient import TestClient

    from api.main import create_app

    tmp = tmp_path_factory.mktemp("api")
    with TestClient(create_app(make_settings(tmp))) as c:
        wait_ready(c)
        yield c


def wait_job(client, job, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        j = client.get(f"/api/jobs/{job}").json()
        if j["status"] in ("done", "error", "cancelled", "timeout"):
            return j
        time.sleep(0.05)
    raise AssertionError(f"job {job} did not finish")
