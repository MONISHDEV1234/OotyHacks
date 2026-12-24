"""FastAPI app factory (backend/backendDocs/04 § 1). Run: uvicorn api.main:app --workers 1."""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from api.http import ApiError, RequestContextMiddleware, install_errors, media_response, safe_file
from api.job_handlers import Ctx, known_names, make_handlers
from api.jobs import JobRunner
from api.logging_setup import setup_logging
from api.routes import dossier, live, read, write
from api.schemas import CONTRACT_VERSION
from api.settings import Settings, get_settings
from api.state import AppState
from api.writer import Writer
from ooty_data.explain import names_of
from ooty_data.gold.media import MediaWriter

log = logging.getLogger("ooty.api")
UPLOAD_MAX_AGE_S = 24 * 3600


def make_store(s: Settings):
    if s.api_mode == "fixtures":
        from api.store.memory import build_fixture_store

        t = time.perf_counter()
        st = build_fixture_store(
            s.fixtures.seed, s.fixtures.n_obs, s.path(s.paths.fixtures_media), render=s.fixtures.render_media
        )
        log.info("fixtures store ready", extra={"n_obs": s.fixtures.n_obs, "s": round(time.perf_counter() - t, 1)})
        return st
    from api.store.gold import GoldStore

    return GoldStore(s.path(s.paths.gold_app), threads=s.duckdb.threads, memory_limit=s.duckdb.memory_limit)


def reload_if_changed(app: FastAPI) -> bool:
    """Swap in a new GoldStore when gold/app/manifest.json changed (backend/backendDocs/04 § 2). In-flight requests
    finish on the old store. A failed load keeps the old store and is reported in /api/health."""
    s: Settings = app.state.settings
    old = app.state.store
    if getattr(old, "kind", "") != "gold":
        return False
    man = s.path(s.paths.gold_app) / "manifest.json"
    try:
        mtime = man.stat().st_mtime
    except FileNotFoundError:
        return False
    if mtime == old.manifest_mtime:
        return False
    try:
        new = make_store(s)
    except Exception as e:  # noqa: BLE001
        app.state.ml_export_status = f"rejected: {e}"
        log.error("gold reload failed; keeping previous gold", extra={"error": str(e)})
        old.manifest_mtime = mtime  # don't retry the same broken build every poll
        return False
    app.state.store = new
    app.state.ml_export_status = "ok"
    log.info("gold reloaded", extra={"version": new.version()})
    return True


async def _watch_gold(app: FastAPI, every_s: float = 2.0) -> None:
    while True:
        await asyncio.sleep(every_s)
        try:
            await asyncio.to_thread(reload_if_changed, app)
        except Exception:  # noqa: BLE001
            log.exception("gold watcher error")


def stay_offline() -> None:
    """Model libraries must not look for updates online: a missing file is an error, never a download."""
    if os.environ.get("OOTY_OFFLINE", "1").strip().lower() not in ("0", "false", "no", "off", ""):
        for k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE"):
            os.environ.setdefault(k, "1")


def media_dir(s: Settings) -> Path:
    return s.path(s.paths.fixtures_media if s.api_mode == "fixtures" else s.paths.media)


def _clean_uploads(s: Settings) -> None:
    up = s.path(s.paths.uploads)
    if not up.exists():
        return
    cutoff = time.time() - UPLOAD_MAX_AGE_S
    for d in up.iterdir():
        if d.is_dir() and d.stat().st_mtime < cutoff:
            shutil.rmtree(d, ignore_errors=True)


def create_app(settings: Settings | None = None, store=None, models_factory=None) -> FastAPI:
    s = settings or get_settings()
    setup_logging(s.path(s.paths.logs), s.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        stay_offline()
        _clean_uploads(s)
        app.state.store = store if store is not None else make_store(s)
        app.state.app_state = AppState(s.path(s.paths.state_db))
        writer = MediaWriter(media_dir(s))
        app.state.writer = Writer(s.writer, names_of(known_names(app.state.store.species_raw())))
        if s.models == "real" or s.demo:
            threading.Thread(target=app.state.writer.warm, daemon=True, name="writer-warm").start()

        def factory():
            if models_factory is not None:
                return models_factory()
            from ooty_models_stub import load_models

            return load_models(
                s.models, world=app.state.store.d.get("_world") if hasattr(app.state.store, "d") else None
            )

        runner = JobRunner(
            app.state.app_state,
            factory,
            queue_max=s.limits.queue_max,
            load_kwargs={
                "models_dir": str(s.path(s.paths.models_dir)),
                "gold_ml_dir": str(s.path(s.paths.gold_ml)),
                "device": "cuda",
            },
        )
        ctx = Ctx(
            app.state.app_state, lambda: app.state.store, writer, lambda: runner.models, s, lambda: app.state.writer
        )
        for kind, h in make_handlers(ctx).items():
            runner.register(kind, h)
        app.state.jobs = runner
        app.state.ml_export_status = "ok"
        runner.start()
        watcher = asyncio.create_task(_watch_gold(app)) if s.api_mode == "gold" else None
        app.state.demo_prep = None
        if s.demo:
            from api.demo import DemoPrep, load_demo

            demo = load_demo(s.path(s.demo_config))
            if "retrain_enabled" in demo:  # demo.yaml wins: no background retrain during the live demo
                s.retrain_enabled = bool(demo["retrain_enabled"])
            app.state.demo_prep = DemoPrep(app, demo)
            app.state.demo_prep.start()
        log.info("api started", extra={"mode": s.api_mode, "models": s.models})
        yield
        if watcher:
            watcher.cancel()
        runner.shutdown()
        app.state.app_state.close()

    app = FastAPI(title="VANA API", version=CONTRACT_VERSION, lifespan=lifespan)
    app.state.settings = s
    install_errors(app)
    app.add_middleware(RequestContextMiddleware)
    if s.dev_cors:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["*"],
            expose_headers=["ETag", "X-Request-ID"],
        )
    for r in (read.router, write.router, live.router, dossier.router):
        app.include_router(r)

    @app.get("/media/{rel:path}", include_in_schema=False)
    def media(rel: str):
        return media_response(media_dir(s), rel)

    @app.get("/{rel:path}", include_in_schema=False)
    def spa(rel: str, request: Request):
        if rel.startswith("api/") or rel == "api":
            raise ApiError(404, "Unknown API endpoint")
        dist = s.path(s.paths.web_dist)
        f = safe_file(dist, rel) if rel else None
        if f is not None:
            return FileResponse(f)
        index = dist / "index.html"
        if index.exists():
            return FileResponse(index, headers={"Cache-Control": "no-cache"})
        raise ApiError(404, "Frontend not built (run the web build) — the API is under /api")

    return app


def __getattr__(name: str):  # `uvicorn api.main:app` builds the app lazily
    if name == "app":
        return create_app()
    raise AttributeError(name)
