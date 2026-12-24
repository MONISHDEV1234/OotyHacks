"""Live analysis, jobs and SSE (backend/backendDocs/06), Discovery Loop and Robustness Lab (04 § 4)."""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response, StreamingResponse

from api import schemas as S
from api.deps import jobs, require_models, require_write, settings, state, store
from api.http import ApiError, not_found, respond
from api.jobs import TERMINAL, Busy
from api.state import robustness_key

router = APIRouter(prefix="/api")
KEEPALIVE_S = 15.0

AUDIO_MAGIC = ((b"RIFF", 0, "wav"), (b"OggS", 0, "ogg"), (b"fLaC", 0, "flac"), (b"ID3", 0, "mp3"))
IMAGE_MAGIC = ((b"\xff\xd8\xff", 0, "jpg"), (b"\x89PNG\r\n\x1a\n", 0, "png"))


def sniff(head: bytes) -> tuple[str, str] | None:
    """(modality, ext) from magic bytes; the client's file name and type are ignored."""
    for magic, off, ext in AUDIO_MAGIC:
        if head[off : off + len(magic)] == magic:
            if ext == "wav" and head[8:12] != b"WAVE":
                return None
            return "audio", ext
    if len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0:
        return "audio", "mp3"  # MPEG frame sync
    for magic, off, ext in IMAGE_MAGIC:
        if head[off : off + len(magic)] == magic:
            return "image", ext
    return None


def _busy() -> ApiError:
    return ApiError(429, "The analysis queue is full; try again in a few seconds", headers={"Retry-After": "5"})


# ---------------------------------------------------------------- analyze
@router.post(
    "/analyze",
    status_code=202,
    response_model=S.JobAccepted,
    dependencies=[Depends(require_write), Depends(require_models)],
)
async def analyze(
    request: Request,
    file: Annotated[list[UploadFile], File(description="One recording, one photo, or one of each")],
    site_id: Annotated[str | None, Form()] = None,
    lat: Annotated[float | None, Form()] = None,
    lon: Annotated[float | None, Form()] = None,
    recorded_at: Annotated[str | None, Form()] = None,
):
    cfg = settings(request)
    lim = cfg.limits
    if lat is not None and not -90 <= lat <= 90 or lon is not None and not -180 <= lon <= 180:
        raise ApiError(422, "lat/lon out of range")
    if (lat is None) != (lon is None):
        raise ApiError(422, "Give both lat and lon, or neither")
    if recorded_at:
        try:
            datetime.fromisoformat(recorded_at)
        except ValueError as e:
            raise ApiError(422, "recorded_at must be ISO 8601") from e
    if site_id and not any(s["id"] == site_id for s in store(request).sites()):
        raise ApiError(422, f"Unknown site_id {site_id}")

    if len(file) > 2:
        raise ApiError(422, "Send one recording, one photo, or one of each")

    job_dir = cfg.path(cfg.paths.uploads) / f"up_{uuid.uuid4().hex[:12]}"
    job_dir.mkdir(parents=True, exist_ok=True)
    try:
        files = [await _store(f, job_dir, lim) for f in file]
        if len({f["modality"] for f in files}) < len(files):
            raise ApiError(422, "Two files must be one recording and one photo")
    except Exception:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise

    files.sort(key=lambda f: f["modality"])  # audio first: the order the fusion rules use
    obs_id = state(request).next_live_id()
    params = {"files": files, "obs_id": obs_id, "site_id": site_id, "lat": lat, "lon": lon, "recorded_at": recorded_at}
    try:
        job_id, pos = jobs(request).submit("analyze", params)
    except Busy as e:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise _busy() from e
    if (w := request.app.state.writer) is not None:  # load its model while ours look at the file
        threading.Thread(target=w.warm, daemon=True, name="writer-warm").start()
    return respond(request, {"job": job_id, "position": pos}, status=202, model=S.JobAccepted)


async def _store(file: UploadFile, job_dir: Path, lim) -> dict:
    """Check one uploaded file and write it to the job's folder."""
    head = await file.read(16)
    kind = sniff(head)
    if kind is None:
        raise ApiError(415, "Unsupported file: send WAV, OGG, FLAC or MP3 audio, or a JPEG or PNG image")
    modality, ext = kind
    name = uuid.uuid4().hex[:8]
    dest = job_dir / f"{modality}_{name}.{ext}"
    max_bytes = (lim.upload_mb if modality == "audio" else lim.image_max_mb) * 2**20
    size = len(head)
    with dest.open("wb") as out:
        out.write(head)
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > max_bytes:
                raise ApiError(413, f"File is larger than {max_bytes // 2**20} MB")
            out.write(chunk)
    _check_content(dest, modality, lim)
    return {
        "path": str(dest),
        "modality": modality,
        "media_id": f"{'aud' if modality == 'audio' else 'img'}_live_{name}",
        "original_name": re.sub(r"[^\w.\-]", "_", (file.filename or ""))[:80],
    }


def _check_content(path: Path, modality: str, lim) -> None:
    if modality == "audio":
        import soundfile as sf

        try:
            info = sf.info(str(path))
            duration = info.frames / float(info.samplerate)
        except Exception:  # noqa: BLE001  (mp3 and odd files: ask ffprobe)
            import subprocess

            try:
                out = subprocess.run(
                    ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=True,
                )
                duration = float(out.stdout.strip())
            except Exception as e:  # noqa: BLE001
                raise ApiError(422, "Could not read the audio file") from e
        if duration > lim.audio_max_s:
            raise ApiError(422, f"Audio is {duration:.0f} s long; the limit is {lim.audio_max_s:.0f} s")
        if duration < lim.audio_min_s:
            raise ApiError(422, f"Audio is shorter than {lim.audio_min_s:.0f} s")
    else:
        from PIL import Image

        Image.MAX_IMAGE_PIXELS = lim.image_max_mpx * 1_000_000
        try:
            with Image.open(path) as im:
                if im.size[0] * im.size[1] > Image.MAX_IMAGE_PIXELS:
                    raise ApiError(422, f"Image is larger than {lim.image_max_mpx} megapixels")
                im.verify()
            with Image.open(path) as im:
                im.load()
        except ApiError:
            raise
        except Exception as e:  # noqa: BLE001  (includes DecompressionBombError)
            raise ApiError(422, "Could not read the image file") from e


# ---------------------------------------------------------------- jobs + SSE
def _job_out(request: Request, j: dict) -> dict:
    out = {"job": j["job_id"], "kind": j["kind"], "status": j["status"], "created_at": j["created_at"]}
    for k in ("started_at", "finished_at", "error", "result_ref"):
        if j.get(k):
            out[k] = j[k]
    pos = jobs(request).position(j["job_id"])
    if pos is not None:
        out["position"] = pos
    return out


@router.get("/jobs/{job_id}", response_model=S.Job)
def get_job(request: Request, job_id: str):
    j = state(request).job(job_id)
    if not j:
        raise not_found("Job", job_id)
    return respond(request, _job_out(request, j), model=S.Job, cache=False)


@router.delete("/jobs/{job_id}", status_code=204, dependencies=[Depends(require_write)])
def cancel_job(request: Request, job_id: str):
    j = state(request).job(job_id)
    if not j:
        raise not_found("Job", job_id)
    if j["status"] in TERMINAL:
        raise ApiError(409, f"Job is already {j['status']}")
    jobs(request).cancel(job_id)
    return Response(status_code=204)


def _sse(seq: int, event: dict) -> str:
    return f"id: {seq}\nevent: stage\ndata: {json.dumps(event, separators=(',', ':'))}\n\n"


def _terminal(event: dict) -> bool:
    return event.get("stage") == "done" or (event.get("status") == "error" and event.get("stage") == "done")


async def _stream(request: Request, job_id: str, last_id: int):
    runner = jobs(request)
    q = runner.subscribe(job_id)
    try:
        yield "retry: 2000\n\n"
        sent = last_id
        for seq, ev in state(request).events(job_id, after=last_id):
            yield _sse(seq, ev)
            sent = seq
            if _terminal(ev):
                return
        j = state(request).job(job_id)
        if j and j["status"] in TERMINAL and not state(request).events(job_id, after=sent):
            return
        while True:
            if await request.is_disconnected():
                return
            try:
                seq, ev = await asyncio.wait_for(q.get(), timeout=KEEPALIVE_S)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            if seq <= sent:
                continue
            yield _sse(seq, ev)
            sent = seq
            if _terminal(ev):
                return
    finally:
        runner.unsubscribe(job_id, q)


def _events_response(request: Request, job_id: str) -> StreamingResponse:
    if not state(request).job(job_id):
        raise not_found("Job", job_id)
    try:
        last = int(request.headers.get("last-event-id", "0") or 0)
    except ValueError:
        last = 0
    return StreamingResponse(
        _stream(request, job_id, last),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/analyze/{job_id}/events")
def analyze_events(request: Request, job_id: str):
    return _events_response(request, job_id)


@router.get("/jobs/{job_id}/events")
def job_events(request: Request, job_id: str):
    return _events_response(request, job_id)


# ---------------------------------------------------------------- discovery loop
def _sealed_ids(request: Request) -> set[str]:
    """Test-unknown items: positives may not come from them."""
    m = store(request).metrics() or {}
    return {
        x["id"]
        for x in m.get("item_scores", [])
        if x.get("is_unknown") and getattr(request.app.state, "eval_mode", False)
    }


@router.post(
    "/discovery/probes",
    status_code=202,
    response_model=S.JobAccepted,
    dependencies=[Depends(require_write), Depends(require_models)],
)
def create_probe(request: Request, body: S.ProbeCreate):
    ids = body.positive_ids + body.negative_ids
    missing = [i for i in ids if not store(request).exists(i)]
    if missing:
        raise ApiError(422, f"{len(missing)} unknown observation id(s)", detail={"unknown": missing[:20]})
    if set(body.positive_ids) & set(body.negative_ids):
        raise ApiError(422, "An observation cannot be both positive and negative")
    sealed = set(body.positive_ids) & _sealed_ids(request)
    if sealed:
        raise ApiError(409, "Sealed test items cannot be used", code="sealed_test_item", detail={"ids": sorted(sealed)})
    probe_id = f"prb_{uuid.uuid4().hex[:8]}"
    state(request).add_probe(
        {"probe_id": probe_id, "name": body.name, "positives": body.positive_ids, "negatives": body.negative_ids},
        status="queued",
    )
    try:
        job_id, pos = jobs(request).submit(
            "discovery",
            {
                "probe_id": probe_id,
                "name": body.name,
                "positive_ids": body.positive_ids,
                "negative_ids": body.negative_ids,
            },
        )
    except Busy as e:
        raise _busy() from e
    return respond(request, {"job": job_id, "position": pos, "probe_id": probe_id}, status=202, model=S.JobAccepted)


def _probe_model(p: dict) -> dict:
    out = {"probe_id": p["probe_id"], "name": p["name"], "positives": p["positives"], "negatives": p["negatives"]}
    if p.get("threshold") is not None:
        out["threshold"] = p["threshold"]
    if p.get("val_auc") is not None:
        out["val_auc"] = p["val_auc"]
    return out


@router.get("/discovery/probes", response_model=list[S.Probe])
def list_probes(request: Request):
    return respond(request, [_probe_model(p) for p in state(request).probes()], cache=False)


@router.get("/discovery/probes/{probe_id}", response_model=S.ProbeDetail)
def get_probe(request: Request, probe_id: str):
    p = state(request).probe(probe_id)
    if not p:
        raise not_found("Probe", probe_id)
    dets = state(request).detections(probe_id)
    summ = {s["id"]: s for s in store(request).summaries_for([o for o, _ in dets])}
    by_site: dict[str, int] = {}
    by_day: dict[str, int] = {}
    out = []
    for oid, score in dets:
        s = summ.get(oid)
        if not s:
            continue
        out.append({"obs": s, "score": score})
        by_site[s["site_id"]] = by_site.get(s["site_id"], 0) + 1
        d = s["recorded_at"][:10]
        by_day[d] = by_day.get(d, 0) + 1
    status = p["status"] if p["status"] in ("queued", "running", "done", "error", "cancelled", "timeout") else "queued"
    body = {
        "probe": _probe_model(p),
        "status": status,
        "detections": out,
        "by_site": [{"site_id": k, "count": v} for k, v in sorted(by_site.items())],
        "by_day": [{"date": k, "count": v} for k, v in sorted(by_day.items())],
    }
    return respond(request, body, model=S.ProbeDetail, cache=False)


@router.post(
    "/discovery/probes/{probe_id}/register",
    status_code=202,
    response_model=S.JobAccepted,
    dependencies=[Depends(require_write), Depends(require_models)],
)
def register_probe(request: Request, probe_id: str):
    p = state(request).probe(probe_id)
    if not p:
        raise not_found("Probe", probe_id)
    if p["status"] != "done":
        raise ApiError(409, "Probe is not trained yet")
    try:
        job_id, pos = jobs(request).submit("discovery_register", {"probe_id": probe_id})
    except Busy as e:
        raise _busy() from e
    return respond(request, {"job": job_id, "position": pos, "probe_id": probe_id}, status=202, model=S.JobAccepted)


# ---------------------------------------------------------------- robustness lab
@router.post(
    "/robustness", response_model=S.RobustnessResult, dependencies=[Depends(require_write), Depends(require_models)]
)
def robustness(request: Request, body: S.RobustnessRequest):
    st = store(request)
    if not st.exists(body.obs_id):
        raise not_found("Observation", body.obs_id)
    req = body.model_dump(mode="json")
    cached = state(request).robustness_by_key(robustness_key(st.version(), req))
    if cached:
        return respond(request, {**cached, "cached": True}, model=S.RobustnessResult)
    result_id = f"rob_{uuid.uuid4().hex[:10]}"
    try:
        job_id, pos = jobs(request).submit("robustness", {"request": req, "result_id": result_id})
    except Busy as e:
        raise _busy() from e
    return respond(request, {"job": job_id, "position": pos}, status=202, model=S.JobAccepted)


@router.get("/robustness/results/{result_id}", response_model=S.RobustnessResult)
def robustness_result(request: Request, result_id: str):
    r = state(request).robustness(result_id)
    if not r:
        raise not_found("Robustness result", result_id)
    return respond(request, r, model=S.RobustnessResult)
