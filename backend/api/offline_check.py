"""`make offline-check`: use the whole app with every outside connection blocked, and say what works.

Inside this process any connection or name lookup that leaves the machine is refused and written down, so a hidden
download fails here and not on stage. Programs we start (ffmpeg, Chromium) and the browser are outside this guard: the
run with the Wi-Fi switched off, after a restart, stays the final test (backend/backendDocs/10-runbook.md).
"""

from __future__ import annotations

import argparse
import io
import json
import re
import shutil
import socket
import sys
import time
from contextlib import contextmanager
from pathlib import Path

OK, WARN, FAIL = "ok", "warn", "fail"
LOCAL = ("127.0.0.1", "localhost", "::1", "0.0.0.0", "testserver", "", None)  # noqa: S104  (names, not a bind)


@contextmanager
def no_internet():
    """Refuse everything that is not this machine; yields the list of refused addresses."""
    refused: list[str] = []
    real = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo

    def local(host) -> bool:
        if isinstance(host, bytes):
            host = host.decode(errors="replace")
        return host in LOCAL or str(host).startswith("127.")

    def stop(host):
        refused.append(str(host))
        raise OSError(f"offline check: connection to {host} refused")

    def guard(fn):
        def connect(self, addr):
            if self.family in (socket.AF_INET, socket.AF_INET6) and not local(addr[0]):
                stop(addr[0])
            return fn(self, addr)

        return connect

    def lookup(host, *a, **k):
        if not local(host):
            stop(host)
        return real[2](host, *a, **k)

    socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = guard(real[0]), guard(real[1]), lookup
    try:
        yield refused
    finally:
        socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = real


def samples(paths: list[Path]) -> list[tuple[str, bytes, str]]:
    """The demo's own upload files, or a made-up chirp and picture when there are none."""
    kinds = {".wav": "audio/wav", ".ogg": "audio/ogg", ".mp3": "audio/mpeg", ".flac": "audio/flac",
             ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}  # fmt: skip
    out = [
        (p.name, p.read_bytes(), kinds[p.suffix.lower()]) for p in paths if p.is_file() and p.suffix.lower() in kinds
    ]
    have = {k.split("/")[0] for _, _, k in out}
    if "audio" not in have:
        import numpy as np
        import soundfile as sf

        t = np.arange(32000 * 4) / 32000
        y = 0.3 * np.sin(2 * np.pi * (2400 + 300 * np.sin(8 * t)) * t) * (np.sin(2 * np.pi * 2 * t) > 0)
        b = io.BytesIO()
        sf.write(b, y.astype("float32"), 32000, format="WAV")
        out.append(("made_up_chirp.wav", b.getvalue(), "audio/wav"))
    if "image" not in have:
        import numpy as np
        from PIL import Image

        b = io.BytesIO()
        noise = np.random.default_rng(2026).integers(60, 160, (480, 640, 3), dtype="uint8")
        Image.fromarray(noise).save(b, "JPEG")
        out.append(("made_up_photo.jpg", b.getvalue(), "image/jpeg"))
    return out


def dashboard(dist: Path) -> tuple[str, str]:
    """Is the built dashboard the real one, and does its page load only its own files?"""
    index = dist / "index.html"
    if not index.exists():
        return FAIL, "not built: run pnpm build:api in frontend/web"
    if outside := re.findall(r"""(?:src|href)=["'](https?://[^"']+)""", index.read_text(encoding="utf-8")):
        return FAIL, f"loads files from the internet: {outside}"
    if any("mock-reload" in f.read_text(encoding="utf-8") for f in (dist / "assets").glob("*.js")):
        return FAIL, "this is the mock-data build: run pnpm build:api in frontend/web"
    return OK, "real build, own files only"


def run(settings, models_factory=None, wait_s: float = 180) -> list[dict]:
    from fastapi.testclient import TestClient

    from api.demo import load_demo
    from api.main import create_app

    checks: list[dict] = []

    def add(name: str, status: str, detail: str = "") -> None:
        checks.append({"check": name, "status": status, "detail": detail})

    with no_internet() as refused, TestClient(create_app(settings, models_factory=models_factory)) as c:
        end = time.monotonic() + wait_s
        while time.monotonic() < end and not (h := c.get("/api/health").json())["models_ready"]:
            if c.app.state.jobs.models_error:
                break
            time.sleep(0.2)
        ready = h["models_ready"]
        add("data", OK if h["store"] == "gold" else WARN, "gold" if h["store"] == "gold" else "fixtures (mock data)")
        add(
            "photo and sound models",
            FAIL if not ready else OK if h["models"] == "real" else WARN,
            f"{c.app.state.jobs.models_error or 'not ready'}" if not ready else h["models"],
        )
        add("writer (language model)", OK if h["writer"]["ready"] else FAIL, h["writer"]["detail"])

        bad = []
        first = c.get("/api/observations?limit=1").json()["items"]
        clusters = c.get("/api/clusters").json()
        urls = [
            "overview",
            "observations",
            "clusters",
            "map",
            "inbox",
            "soundscapes",
            "trends",
            "data-health",
            "metrics",
        ]
        urls += [f"observations/{first[0]['id']}"] if first else []
        urls += [f"clusters/{clusters[0]['id']}"] if clusters else []
        for u in urls:
            if (r := c.get(f"/api/{u}")).status_code != 200:
                bad.append(f"{u}: {r.status_code}")
        if (r := c.get("/api/ghost")).status_code not in (200, 404):  # 404 = not run yet, the page says so
            bad.append(f"ghost: {r.status_code}")
        add("every page's data", FAIL if bad else OK, "; ".join(bad) or f"{len(urls) + 1} requests")

        demo = load_demo(settings.path(settings.demo_config))
        own = [settings.path(Path(p)) for p in demo.get("upload_samples") or []]
        last = None
        for name, data, kind in samples(own) if ready else []:
            t = time.perf_counter()
            r = c.post("/api/analyze", files={"file": (name, data, kind)})
            if r.status_code != 202:
                add(f"upload {name}", FAIL, r.text[:120])
                continue
            job, j = r.json()["job"], {"status": "timeout"}
            while time.perf_counter() - t < wait_s:
                j = c.get(f"/api/jobs/{job}").json()
                if j["status"] in ("done", "error", "cancelled", "timeout"):
                    break
                time.sleep(0.1)
            if j["status"] != "done":
                add(f"upload {name}", FAIL, f"{j['status']}: {j.get('error')}")
                continue
            last = j["result_ref"]
            o = c.get(f"/api/observations/{last}").json()
            took = time.perf_counter() - t
            wrote = o["explanation"]["source"]
            add(f"upload {name}", OK, f"{o['fusion']['bucket']} in {took:.1f} s")
            add(
                "  its explanation",
                OK if wrote in ("local", "adaption_local") else WARN,
                f"{wrote}: {o['explanation']['en']}",
            )
        if last:
            r = c.get(f"/api/dossier/observation/{last}")
            add("dossier", OK if r.status_code == 200 else FAIL, "page")
            if shutil.which(settings.chromium):
                r = c.get(f"/api/dossier/observation/{last}?format=pdf")
                add("dossier PDF", OK if r.status_code == 200 else FAIL, f"{len(r.content) // 1024} KB")
            else:
                add("dossier PDF", WARN, f"{settings.chromium} not found: print the page from the browser")
        add("dashboard files", *dashboard(settings.path(settings.paths.web_dist)))
        add(
            "outside connections",
            FAIL if refused else OK,
            f"tried and refused: {sorted(set(refused))}" if refused else "none attempted",
        )
    return checks


def main(argv: list[str] | None = None) -> int:
    from api.demo import MARK, _print_safe
    from api.settings import load_settings
    from ooty_data.core.runrecord import get_git_commit

    ap = argparse.ArgumentParser(prog="python -m api.offline_check")
    ap.add_argument("--mode", choices=["fixtures", "gold"])
    ap.add_argument("--models", choices=["stub", "real"])
    a = ap.parse_args(argv)
    s = load_settings(
        **{k: v for k, v in {"api_mode": a.mode, "models": a.models}.items() if v}, demo=False, log_level="WARNING"
    )
    checks = run(s)
    good = not any(c["status"] == FAIL for c in checks)
    out = s.path(s.paths.cache) / "offline_check.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    body = {"ok": good, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "git_commit": get_git_commit(s.root),
            "mode": s.api_mode, "models": s.models, "writer": s.writer.model, "checks": checks}  # fmt: skip
    out.write_text(json.dumps(body, indent=1, ensure_ascii=False), encoding="utf-8")
    lines = ["", "── offline check " + "─" * 43]
    lines += [f" {MARK[c['status']]} {c['check']:<26} {c['detail']}" for c in checks]
    lines.append(" WORKS OFFLINE (now repeat with the Wi-Fi off)" if good else " NOT YET: fix the ✘ lines")
    _print_safe("\n".join(lines))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
