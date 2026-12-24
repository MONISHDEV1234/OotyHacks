"""Read endpoints (backend/backendDocs/04 § 4): health, overview, observations, clusters, map, soundscapes,
trends, data health, metrics."""

from __future__ import annotations

import json
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from api import schemas as S
from api.deps import state, store, tau_conflict
from api.ghost import report as ghost_report
from api.http import ApiError, not_found, respond, respond_cached
from api.store.base import BadCursor, ObsQuery

router = APIRouter(prefix="/api")


def review_of(request: Request, item_id: str) -> dict | None:
    st = state(request).status_of(item_id)
    if not st:
        return None
    r = {"status": st["status"], "at": st["updated_at"]}
    if st.get("note"):
        r["note"] = st["note"]
    if st.get("updated_by"):
        r["by"] = st["updated_by"]
    return r


def _intake(request: Request) -> dict | None:
    """Organiser intake progress written by `python -m ooty_data organiser` (02 § 3 step 7)."""
    s = request.app.state.settings
    p = s.path(s.paths.intake_status)
    try:
        return json.loads(p.read_text()) if p.exists() else None
    except (OSError, ValueError):
        return None


@router.get("/health", response_model=S.Health)
def health(request: Request):
    app = request.app
    j = app.state.jobs
    s = app.state.store
    gpu = None
    try:
        import torch  # optional; only on the demo laptop

        if torch.cuda.is_available():
            free, total = torch.cuda.mem_get_info()
            gpu = {"vram_used_mb": (total - free) // 2**20, "vram_total_mb": total // 2**20}
    except Exception:  # noqa: BLE001
        gpu = None
    body = {
        "ok": True,
        "mode": "live",
        "store": s.kind,
        "models_ready": bool(j.models_ready),
        "models": app.state.settings.models,
        "gold_version": s.version(),
        "ml_export": getattr(app.state, "ml_export_status", "ok"),
        "queue_length": j.queue_length(),
        "gpu_worker": j.worker_state(),
        "gpu": gpu,
    }
    ready, why = app.state.writer.status()
    body["writer"] = {"ready": ready, "model": app.state.settings.writer.model, "detail": why}
    return respond(request, body, model=S.Health, cache=False)


@router.get("/overview", response_model=S.Overview)
def overview(request: Request):
    st = store(request)
    base = st.overview_static()
    statuses = state(request).statuses()
    clusters = st.list_clusters()
    new = sum(1 for c in clusters if statuses.get(c["id"], {}).get("status", "new") == "new")
    inbox = _inbox(request)[:5]
    body = {**base, "new_clusters": new, "top_priorities": inbox, "sites": st.sites()}
    intake = _intake(request)
    if intake:
        body["intake"] = {k: intake[k] for k in ("status", "stage", "started_at") if intake.get(k)}
    return respond(request, body, model=S.Overview)


@router.get("/observations", response_model=S.Page[S.ObservationSummary])
def list_observations(
    request: Request,
    bucket: Annotated[list[Literal["known", "unfamiliar", "ambiguous", "noise"]] | None, Query()] = None,
    modality: Literal["audio", "image", "tabular"] | None = None,
    missing: Literal["audio", "image", "tabular"] | None = None,
    site: Annotated[list[str] | None, Query(max_length=50)] = None,
    from_: Annotated[str | None, Query(alias="from")] = None,
    to: str | None = None,
    conf_min: Annotated[float | None, Query(ge=0, le=1)] = None,
    conflict: bool | None = None,
    q: Annotated[str | None, Query(max_length=64)] = None,
    cluster: str | None = None,
    sort: Literal["time", "priority", "confidence"] = "time",
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
):
    allowed = {
        "bucket",
        "modality",
        "missing",
        "site",
        "from",
        "to",
        "conf_min",
        "conflict",
        "q",
        "cluster",
        "sort",
        "cursor",
        "limit",
    }
    unknown = set(request.query_params) - allowed
    if unknown:
        raise ApiError(422, f"Unknown query parameter(s): {', '.join(sorted(unknown))}")
    query = ObsQuery(
        bucket=bucket or [],
        modality=modality,
        missing=missing,
        site=site or [],
        from_=from_,
        to=to,
        conf_min=conf_min,
        conflict=conflict,
        q=q,
        cluster=cluster,
        sort=sort,
        cursor=cursor,
        limit=limit,
    )
    try:
        items, nxt, total = store(request).list_observations(query, tau_conflict(request))
    except BadCursor as e:
        raise ApiError(400, "Invalid cursor") from e
    return respond(request, {"items": items, "next_cursor": nxt, "total": total})


@router.get("/observations/{obs_id}", response_model=S.Observation)
def get_observation(request: Request, obs_id: str):
    obs = store(request).get_observation(obs_id) or state(request).live(obs_id)
    if obs is None:
        raise not_found("Observation", obs_id)
    rv = review_of(request, obs_id)
    if rv:
        obs = {**obs, "review": rv}
    return respond(request, obs, model=S.Observation)


def _with_status(request: Request, c: dict) -> dict:
    st = state(request).status_of(c["id"])
    out = {k: v for k, v in c.items() if k != "member_ids"}
    if st:
        out["status"] = st["status"]
    return out


@router.get("/clusters", response_model=list[S.Cluster])
def list_clusters(request: Request):
    return respond(request, [_with_status(request, c) for c in store(request).list_clusters()])


@router.get("/clusters/{cid}", response_model=S.ClusterDetail)
def get_cluster(request: Request, cid: str):
    st = store(request)
    c = st.get_cluster(cid)
    if c is None:
        raise not_found("Cluster", cid)
    members = st.summaries_for(c["member_ids"][:500])
    return respond(request, {**_with_status(request, c), "members": members}, model=S.ClusterDetail)


@router.get("/map", response_model=S.MapPoints)
def map_points(request: Request):
    return respond_cached(request, "map", lambda: store(request).map_points())


@router.get("/soundscapes", response_model=list[S.Soundscape])
def list_soundscapes(request: Request):
    return respond(request, store(request).list_soundscapes())


@router.get("/soundscapes/{sid}", response_model=S.Soundscape)
def get_soundscape(request: Request, sid: str):
    s = store(request).get_soundscape(sid)
    if s is None:
        raise not_found("Soundscape", sid)
    return respond(request, s, model=S.Soundscape)


@router.get("/trends", response_model=S.Trends)
def trends(
    request: Request,
    site: str | None = None,
    from_: Annotated[str | None, Query(alias="from")] = None,
    to: str | None = None,
):
    return respond(request, store(request).trends(site, from_, to), model=S.Trends)


@router.get("/data-health", response_model=S.DataHealth)
def data_health(request: Request):
    dh = dict(store(request).data_health() or {"sources": [], "name_flags": []})
    intake = _intake(request)
    if intake and intake.get("stages"):
        dh["intake_stages"] = [{k: s[k] for k in ("stage", "status", "seconds") if k in s} for s in intake["stages"]]
    return respond(request, dh, model=S.DataHealth)


@router.get("/metrics", response_model=S.Metrics)
def metrics(request: Request):
    m = store(request).metrics()
    if m is None:
        raise ApiError(404, "No metrics exported yet")
    return respond(request, m, model=S.Metrics)


@router.get("/ghost", response_model=S.GhostReport)
def ghost(request: Request):
    s = request.app.state.settings
    r = ghost_report(s.path(s.paths.ghost))
    if r is None:
        raise ApiError(404, "No Ghost Population results yet: run `python -m ooty_ghost run`, then `evaluate`")
    return respond(request, r, model=S.GhostReport)


# ---------------------------------------------------------------- inbox (read side, shared with overview)
def _inbox(request: Request) -> list[dict]:
    st = store(request)
    statuses = state(request).statuses()
    items = []
    for it in st.inbox_base():
        s = statuses.get(it["id"])
        x = dict(it)
        if s:
            x["status"] = s["status"]
            if s.get("note"):
                x["note"] = s["note"]
        items.append(x)
    for m in state(request).manual_items():
        s = statuses.get(m["item_id"], {})
        summ = st.summaries_for(m["obs_ids"][:1])
        items.append(
            {
                "id": m["item_id"],
                "kind": "cluster",
                "ref_id": m["item_id"],
                "rank": 0,
                "priority": {
                    "score": 0,
                    "novelty": 0,
                    "recurrence": 0,
                    "ecological_anomaly": 0,
                    "signal_clarity": 0,
                    "cross_modal_support": 0,
                    "iucn_weight": 0,
                },
                "status": s.get("status", "new"),
                "title": m["title"],
                **({"note": s.get("note") or m["note"]} if (s.get("note") or m["note"]) else {}),
                "why": f"Manual selection of {len(m['obs_ids'])} observations",
                **(
                    {"thumb_url": summ[0].get("thumb_url") or summ[0].get("mini_spec_url")}
                    if summ and (summ[0].get("thumb_url") or summ[0].get("mini_spec_url"))
                    else {}
                ),
            }
        )
    items.sort(key=lambda x: (x["status"] == "artefact", -x["priority"]["score"]))
    for k, x in enumerate(items, 1):
        x["rank"] = k
    return items


@router.get("/inbox", response_model=list[S.InboxItem])
def inbox(request: Request):
    return respond(request, _inbox(request))


@router.get("/pulse", response_model=list[S.SitePulse])
def pulse(request: Request, site: str | None = None):
    """Ecosystem Pulse (backend/backendDocs/04 § 4). NDSI/ACI are supporting indicators, not model output."""
    st = store(request)
    if site is not None and site not in {s["id"] for s in st.sites()}:
        raise not_found("Site", site)
    return respond(
        request, [S.SitePulse.model_validate(p).model_dump(mode="json", exclude_none=True) for p in st.pulse(site)]
    )


@router.get("/candidates", response_model=list[S.CandidateTaxon])
def candidates(request: Request):
    """Audio and image unknown clusters that co-occur: candidates for one taxon, never a species claim."""
    return respond(
        request,
        [
            S.CandidateTaxon.model_validate(c).model_dump(mode="json", exclude_none=True)
            for c in store(request).candidates()
        ],
    )
