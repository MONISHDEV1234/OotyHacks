"""Errors, JSON responses with ETag, dependencies, safe static files (backend/backendDocs/04 § 3, 08 § 3)."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware

log = logging.getLogger("ooty.api")

STATUS_CODE = {
    400: "bad_request",
    401: "unauthorized",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media",
    422: "validation_error",
    429: "busy",
    503: "models_unavailable",
    500: "internal",
}


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        message: str,
        code: str | None = None,
        detail: dict | None = None,
        headers: dict | None = None,
    ):
        self.status, self.message = status, message
        self.code = code or STATUS_CODE.get(status, "error")
        self.detail, self.headers = detail, headers


def not_found(what: str, ident: str) -> ApiError:
    return ApiError(404, f"{what} {ident} not found")


def _clean(o):
    if isinstance(o, float) and not math.isfinite(o):
        return None
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_clean(v) for v in o]
    return o


def respond(
    request: Request, payload, status: int = 200, model: type[BaseModel] | None = None, cache: bool = True
) -> Response:
    """Validate against the contract (if a model is given), serialise, add ETag, answer 304 when unchanged."""
    if model is not None:
        payload = model.model_validate(payload).model_dump(mode="json", exclude_none=True, by_alias=True)
    elif isinstance(payload, BaseModel):
        payload = payload.model_dump(mode="json", exclude_none=True, by_alias=True)
    body = json.dumps(_clean(payload), separators=(",", ":"), ensure_ascii=False).encode()
    headers = {}
    if cache and request.method == "GET" and status == 200:
        etag = '"' + hashlib.sha1(body, usedforsecurity=False).hexdigest()[:20] + '"'
        headers["ETag"] = etag
        headers["Cache-Control"] = "no-cache"
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
    return Response(body, status_code=status, media_type="application/json", headers=headers)


def respond_cached(request: Request, key: str, build) -> Response:
    """For responses that change only when gold changes (e.g. /api/map, ~40k points): encode once per store
    version, then answer from memory (ETag/304 as usual). A hot reload changes the version, which drops the old
    entries."""
    st = request.app.state.store
    ver = st.version()
    cache = request.app.state.__dict__.setdefault("body_cache", {})
    if cache.get("_version") != ver:
        cache.clear()
        cache["_version"] = ver
    if key not in cache:
        body = json.dumps(_clean(build()), separators=(",", ":"), ensure_ascii=False).encode()
        cache[key] = (body, '"' + hashlib.sha1(body, usedforsecurity=False).hexdigest()[:20] + '"')
    body, etag = cache[key]
    headers = {"ETag": etag, "Cache-Control": "no-cache"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


def error_body(code: str, message: str, detail: dict | None = None) -> dict:
    e = {"code": code, "message": message}
    if detail:
        e["detail"] = detail
    return {"error": e}


def install_errors(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api(request: Request, exc: ApiError):
        return JSONResponse(error_body(exc.code, exc.message, exc.detail), status_code=exc.status, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _val(request: Request, exc: RequestValidationError):
        errs = [{"loc": [str(x) for x in e["loc"]], "msg": e["msg"]} for e in exc.errors()]
        return JSONResponse(error_body("validation_error", "Request is not valid", {"errors": errs}), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        return JSONResponse(
            error_body(STATUS_CODE.get(exc.status_code, "error"), str(exc.detail)), status_code=exc.status_code
        )

    @app.exception_handler(Exception)
    async def _any(request: Request, exc: Exception):
        rid = getattr(request.state, "request_id", "-")
        log.exception("unhandled error (request %s)", rid)
        return JSONResponse(error_body("internal", "Internal error", {"request_id": rid}), status_code=500)


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Request ID + timing log line per request (no bodies, no query values beyond the path)."""

    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        request.state.request_id = rid
        t = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            ms = round((time.perf_counter() - t) * 1000, 1)
            if request.url.path.startswith("/api"):
                lvl = logging.WARNING if ms > 500 else logging.INFO
                log.log(
                    lvl,
                    "request",
                    extra={
                        "request_id": rid,
                        "method": request.method,
                        "path": request.url.path,
                        "status": status,
                        "ms": ms,
                    },
                )
        response.headers["X-Request-ID"] = rid
        return response


def safe_file(base: Path, rel: str) -> Path | None:
    """Resolve `rel` inside `base`; refuse traversal, dotfiles, symlinks and non-files (08 § 3)."""
    if not rel or "\x00" in rel:
        return None
    parts = Path(rel).parts
    if any(p.startswith(".") for p in parts) or Path(rel).is_absolute():
        return None
    base = base.resolve()
    target = base / rel
    try:
        resolved = target.resolve(strict=True)
    except (FileNotFoundError, RuntimeError, OSError):
        return None
    cur = base
    for p in parts:  # no symlink anywhere along the path
        cur = cur / p
        if cur.is_symlink():
            return None
    if base not in resolved.parents or not resolved.is_file():
        return None
    return resolved


def media_response(base: Path, rel: str) -> Response:
    f = safe_file(base, rel)
    if f is None:
        raise ApiError(404, "Media not found")
    return FileResponse(f, headers={"Cache-Control": "public, max-age=86400, immutable"})
