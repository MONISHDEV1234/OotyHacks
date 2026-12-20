"""Access to app-wide objects from request handlers."""

from __future__ import annotations

from fastapi import Request

from api.http import ApiError


def store(request: Request):
    return request.app.state.store


def state(request: Request):
    return request.app.state.app_state


def jobs(request: Request):
    return request.app.state.jobs


def settings(request: Request):
    return request.app.state.settings


def tau_conflict(request: Request) -> float:
    m = request.app.state.store.metrics()
    return float(m["thresholds"]["tau_conflict"]) if m else 0.35


def require_write(request: Request) -> None:
    """LAN mode only: if a write token is configured, POST/PATCH/DELETE need X-Write-Token (08 § 3)."""
    tok = request.app.state.settings.write_token
    if tok and request.headers.get("x-write-token") != tok:
        raise ApiError(401, "Write token required")


def require_models(request: Request) -> None:
    j = request.app.state.jobs
    if not j.models_ready:
        msg = f"Models are unavailable: {j.models_error}" if j.models_error else "Models are warming up (about 40 s)"
        raise ApiError(503, msg)
