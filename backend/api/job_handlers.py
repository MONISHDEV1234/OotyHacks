"""Job handlers run by the GPU worker (backend/backendDocs/06 § 5, 04 § 4). Model calls only happen here."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from pathlib import Path

from PIL import Image

from api import schemas as S
from api.jobs import JobContext
from api.state import IST, robustness_key
from ooty_data.gold.assemble import Bundle, apply_row, assemble
from ooty_data.gold.media import SPEC_META, MediaWriter, load_audio
from ooty_data.silver.quality import audio_quality, image_quality

log = logging.getLogger("ooty.api")
ORDER = list(S.STAGES)


class Ctx:
    """What handlers need from the app: store getter, state, media writer, models getter, settings."""

    def __init__(self, app_state, get_store, writer: MediaWriter, get_models, settings, get_writer=None):
        self.state = app_state
        self.get_store = get_store
        self.writer = writer
        self.get_models = get_models
        self.settings = settings
        self.get_writer = get_writer or (lambda: None)


class StageTracker:
    """Keeps the stage order complete for the UI: missing stages are emitted as skipped."""

    def __init__(self, ctx: JobContext):
        self.ctx = ctx
        self.i = 0

    def to(self, stage: str, status: str, **kw) -> None:
        target = ORDER.index(stage)
        while self.i < target:
            if ORDER[self.i] != stage:
                self.ctx.emit(ORDER[self.i], "done", detail="skipped")
            self.i += 1
        self.ctx.emit(stage, status, **kw)
        if status == "done":
            self.i = target + 1


def make_handlers(c: Ctx) -> dict:
    def analyze(ctx: JobContext, p: dict) -> str:
        tr = StageTracker(ctx)
        tr.to("received", "done", ms=0)
        path = Path(p["path"])
        t = time.perf_counter()
        meta: dict = {
            "obs_id": p["obs_id"],
            "media_id": p["media_id"],
            "modality": p["modality"],
            "original_name": p.get("original_name"),
            "work_dir": str(path.parent),
        }
        if p["modality"] == "audio":
            y = load_audio(path)
            meta["quality"] = audio_quality(y)
            meta["duration_s"] = round(len(y) / 32000, 3)
        else:
            img = Image.open(path)
            img.load()
            meta["quality"] = image_quality(img)
            meta["width"], meta["height"] = img.size
        qual_ms = int((time.perf_counter() - t) * 1000)
        ctx.check()
        result = None
        for ev in c.get_models().analyze(str(path), meta):
            ctx.check()
            if hasattr(ev, "stage"):
                if ev.stage in ("received", "done", "explanation"):
                    continue
                tr.to(
                    ev.stage,
                    ev.status,
                    ms=(ev.ms or 0) + (qual_ms if ev.stage == "quality" and ev.status == "done" else 0)
                    if ev.status == "done"
                    else None,
                    detail=ev.detail,
                )
            else:
                result = ev
        if result is None:
            raise RuntimeError("model returned no result")
        tr.to("explanation", "started")
        obs = build_live_observation(c, p, meta, result.row, y if p["modality"] == "audio" else img)
        t, note = time.perf_counter(), "template text"
        if (w := c.get_writer()) is not None:
            obs["explanation"], why = w.explain(obs)
            if why.startswith("template"):
                log.info("template text kept", extra={"why": why})  # for us; the page only says which text it is
            else:
                note = why
        ctx.check()
        c.state.put_live(p["obs_id"], ctx.job_id, obs)
        tr.to("explanation", "done", ms=int((time.perf_counter() - t) * 1000), detail=note)
        tr.to("done", "done", observation_id=p["obs_id"])
        return p["obs_id"]

    def robustness(ctx: JobContext, p: dict) -> str:
        from ooty_models_stub import Perturbation

        req = p["request"]
        store = c.get_store()
        base = store.get_observation(req["obs_id"])
        ctx.emit("received", "started")
        res = c.get_models().perturb_and_score(
            req["obs_id"],
            Perturbation(
                snr_db=req.get("snr_db"),
                noise_kind=req.get("noise_kind", "rain"),
                blur_sigma=req.get("blur_sigma"),
                drop=tuple(req.get("drop") or ()),
                remove_location=bool(req.get("remove_location")),
            ),
        )
        new = apply_row(base, res.row, store.species_raw(), remove_location=bool(req.get("remove_location")))
        payload = S.RobustnessResult(baseline=base, observation=new, cached=False).model_dump(
            mode="json", exclude_none=True
        )
        c.state.put_robustness(
            p["result_id"], req["obs_id"], req, payload, cache_key=robustness_key(store.version(), req)
        )
        ctx.emit("done", "done", detail=json.dumps({"result_ref": p["result_id"]}))
        return p["result_id"]

    def discovery(ctx: JobContext, p: dict) -> str:
        m = c.get_models()
        ctx.emit("received", "started")
        probe = m.discovery_train(p["name"], p["positive_ids"], p["negative_ids"])
        c.state.update_probe(p["probe_id"], threshold=probe.threshold, val_auc=probe.val_auc, status="running")
        ctx.check()
        dets = m.discovery_scan(probe)
        c.state.set_detections(p["probe_id"], [(d.obs_id, d.score) for d in dets])
        c.state.update_probe(p["probe_id"], status="done")
        ctx.emit("done", "done", detail=json.dumps({"result_ref": p["probe_id"]}))
        return p["probe_id"]

    def discovery_register(ctx: JobContext, p: dict) -> str:
        from ooty_models_stub import Probe

        pr = c.state.probe(p["probe_id"])
        key = c.get_models().discovery_register(
            Probe(pr["probe_id"], pr["name"], pr["positives"], pr["negatives"], pr["threshold"] or 0.5, pr["val_auc"])
        )
        c.state.register_class(key, pr["probe_id"], pr["name"])
        ctx.emit("done", "done", detail=json.dumps({"result_ref": key}))
        return key

    def retrain(ctx: JobContext, p: dict) -> str:
        fb = c.state.unused_feedback()
        deltas = c.get_models().retrain_heads(
            [{"obs_id": f["obs_id"], "action": f["action"], "species_key": f["species_key"]} for f in fb]
        )
        c.state.mark_feedback_used([f["id"] for f in fb], ctx.job_id)
        ctx.emit("done", "done", detail=json.dumps({"result_ref": ctx.job_id, "deltas": deltas}))
        return ctx.job_id

    return {
        "analyze": analyze,
        "robustness": robustness,
        "discovery": discovery,
        "discovery_register": discovery_register,
        "retrain": retrain,
    }


def build_live_observation(c: Ctx, p: dict, meta: dict, row: dict, signal) -> dict:
    """Backend post-steps for a live result: media, ecology, priority, template explanation (06 § 5)."""
    store = c.get_store()
    key = f"live|{p['media_id']}"
    q = meta["quality"]
    m: dict = {"media_id": p["media_id"], "modality": p["modality"]}
    sites = store.sites()
    site_id = p.get("site_id")
    site = next((s for s in sites if s["id"] == site_id), None)
    if site is None:
        lat, lon = p.get("lat"), p.get("lon")
        if lat is not None and lon is not None:
            near = min(sites, key=lambda s: (s["lat"] - lat) ** 2 + (s["lon"] - lon) ** 2)
            site = {
                "id": "site_upload",
                "name": "Uploaded location",
                "lat": lat,
                "lon": lon,
                "elevation_m": near["elevation_m"],
            }
        else:
            site = {
                "id": "site_upload",
                "name": "Uploaded (no location)",
                "lat": sites[0]["lat"],
                "lon": sites[0]["lon"],
                "elevation_m": sites[0]["elevation_m"],
            }
    m["site_id"] = site["id"]
    m["recorded_at"] = p.get("recorded_at") or datetime.now(IST).isoformat(timespec="seconds")
    if p["modality"] == "audio":
        y = signal
        m.update(
            {
                "duration_s": meta["duration_s"],
                "sample_rate": 32000,
                "snr_db": q["snr_db"],
                "rain_energy": q["rain_energy"],
                "wind_energy": q["wind_energy"],
                "q_audio": q["q_audio"],
                "spec_meta": SPEC_META,
                "spectrogram_url": c.writer.spectrogram(p["media_id"], y, key),
                "clip_url": c.writer.clip(p["media_id"], y, key),
            }
        )
        c.writer.mini_spectrogram(p["media_id"], y, key)
    else:
        img = signal
        boxes = [b for b in row.get("boxes", []) if b["label"] == "animal"]
        iq = image_quality(img, boxes)
        url, thumb = c.writer.image(p["media_id"], img, key)
        m.update(
            {
                "width": img.size[0],
                "height": img.size[1],
                "blur": iq["blur"],
                "brightness": iq["brightness"],
                "ir": iq["ir"],
                "occlusion": 0.0,
                "q_image": iq["q_image"],
                "url": url,
                "thumb_url": thumb,
            }
        )
    regions = [{**g, "obs_id": p["obs_id"]} for g in row.get("regions", [])]
    boxes = [{**b, "media_id": p["media_id"], "box_id": i} for i, b in enumerate(row.get("boxes", []))]
    sites_all = sites + ([site] if site["id"] == "site_upload" else [])
    bundle = Bundle(
        species=store.species_raw(),
        sites=sites_all,
        media=[m],
        results=[row],
        boxes=boxes,
        regions=regions,
        nearby_records=store.nearby_records(),
    )
    obs = assemble(bundle)["observations"][p["obs_id"]]
    return S.Observation.model_validate(obs).model_dump(mode="json", exclude_none=True)
