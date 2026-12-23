"""Inbox and feedback writes (backend/backendDocs/04 § 4). Persist to SQLite only."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from api import schemas as S
from api.deps import jobs, require_write, settings, state, store
from api.http import ApiError, not_found, respond
from api.jobs import Busy
from api.routes.read import _inbox

router = APIRouter(prefix="/api", dependencies=[Depends(require_write)])
RETRAIN_AFTER = 5


def _known_item(request: Request, item_id: str) -> bool:
    if any(i["id"] == item_id for i in store(request).inbox_base()):
        return True
    if store(request).get_cluster(item_id) or store(request).exists(item_id):
        return True
    return any(m["item_id"] == item_id for m in state(request).manual_items())


@router.patch("/inbox/{item_id}", response_model=S.InboxItem)
def patch_inbox(request: Request, item_id: str, body: S.InboxPatch):
    if not _known_item(request, item_id):
        raise not_found("Inbox item", item_id)
    if body.status is None and body.note is None:
        raise ApiError(422, "Nothing to change: give status and/or note")
    state(request).set_status(item_id, body.status, body.note, body.by)
    item = next((i for i in _inbox(request) if i["id"] == item_id), None)
    if item is None:  # an observation not in the ranked inbox: return a minimal item
        st = state(request).status_of(item_id)
        obs = store(request).get_observation(item_id)
        item = {
            "id": item_id,
            "kind": "observation",
            "ref_id": item_id,
            "rank": 0,
            "priority": obs["priority"],
            "status": st["status"],
            "title": "Observation",
            "why": "Reviewed outside the ranked inbox",
            **({"note": st["note"]} if st.get("note") else {}),
        }
    return respond(request, item, model=S.InboxItem)


@router.post("/inbox", response_model=S.InboxItem, status_code=201)
def create_manual(request: Request, body: S.ManualInboxCreate):
    missing = [o for o in body.obs_ids if not store(request).exists(o)]
    if missing:
        raise ApiError(422, f"{len(missing)} unknown observation id(s)", detail={"unknown": missing[:20]})
    item_id = state(request).add_manual(body.title, body.note, body.obs_ids)
    item = next(i for i in _inbox(request) if i["id"] == item_id)
    return respond(request, item, status=201, model=S.InboxItem)


@router.post("/feedback", response_model=S.FeedbackOut)
def feedback(request: Request, body: S.FeedbackIn):
    if not (store(request).exists(body.obs_id) or state(request).live(body.obs_id)):
        raise not_found("Observation", body.obs_id)
    if body.action == "relabel" and not body.species_key:
        raise ApiError(422, "relabel needs species_key")
    if body.species_key and body.species_key not in {s["key"] for s in store(request).species()}:
        raise ApiError(422, f"Unknown species_key {body.species_key}")
    state(request).add_feedback(body.obs_id, body.action, body.species_key)
    out = {"accepted": True}
    if settings(request).retrain_enabled and len(state(request).unused_feedback()) >= RETRAIN_AFTER:
        try:
            out["retrain_job"] = jobs(request).submit("retrain", {})[0]
        except Busy:
            pass
    return respond(request, out, model=S.FeedbackOut)
