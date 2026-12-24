"""Job handlers run by the GPU worker (backend/backendDocs/06 § 5, 04 § 4). Model calls only happen here."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from pathlib import Path

import yaml
from PIL import Image

from api import schemas as S
from api.jobs import JobContext
from api.settings import ROOT
from api.state import IST, robustness_key
from ooty_data.gold.assemble import NOISE_SAID, Bundle, apply_row, assemble
from ooty_data.gold.media import SPEC_META, MediaWriter, load_audio
from ooty_data.silver.quality import audio_quality, image_quality
from ooty_models_stub.fusion import Thresholds, join_rows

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
        if target < self.i:
            return  # already reported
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
        rows, signals, metas = [], [], []
        # place check: the site chosen for the upload, or the coordinates typed in; without either there is no check
        here = next((s for s in c.get_store().sites() if s["id"] == p.get("site_id")), p)
        both = len(p["files"]) > 1
        steps: dict[str, dict] = {}  # two files: each step is reported once, with the time and result of both
        for file in p["files"]:
            t = time.perf_counter()
            meta, signal = measure(file, p["obs_id"])
            meta["lat"], meta["lon"] = here.get("lat"), here.get("lon")
            qual_ms = int((time.perf_counter() - t) * 1000)
            ctx.check()
            if both and not steps:
                tr.to("quality", "started")
            result = None
            for ev in c.get_models().analyze(file["path"], meta):
                ctx.check()
                if not hasattr(ev, "stage"):
                    result = ev
                    continue
                if ev.stage in ("received", "done", "explanation"):
                    continue
                ms = (ev.ms or 0) + (qual_ms if ev.stage == "quality" else 0) if ev.status == "done" else None
                if not both:
                    tr.to(ev.stage, ev.status, ms=ms, detail=ev.detail)
                elif ev.status == "done":
                    step = steps.setdefault(ev.stage, {"ms": 0, "detail": []})
                    step["ms"] += ms
                    if ev.detail and ev.detail not in step["detail"]:
                        step["detail"].append(ev.detail)
            if result is None:
                raise RuntimeError("model returned no result")
            rows.append(result.row)
            signals.append(signal)
            metas.append(meta)
        row = rows[0]
        if both:
            m = c.get_store().metrics()
            row = join_rows(rows, m["lambda"], Thresholds(**m["thresholds"]))
            if check := getattr(c.get_models(), "place_check", None):  # on the name the two files give together
                check(row, metas[0], tuple(x["modality"] for x in p["files"]))
            steps.setdefault("fusion", {"ms": 0})["detail"] = [f"sound and photo, conflict {row['conflict']:.2f}"]
            for stage in sorted(steps, key=ORDER.index):
                tr.to(stage, "done", ms=steps[stage]["ms"], detail=" · ".join(steps[stage]["detail"]) or None)
        obs = build_live_observation(c, p, metas, row, signals)
        near = obs["fusion"].get("closest_known")
        tr.to("ecology", "done", ms=0, detail=place_note(obs))
        tr.to(
            "taxonomy",
            "done",
            ms=0,
            detail=near["species"]["common"] if near else "only looked up for unfamiliar animals",
        )
        # the answer is on the page now; its text follows a few seconds later
        c.state.put_live(p["obs_id"], ctx.job_id, obs)
        tr.to("explanation", "started", observation_id=p["obs_id"])
        t, note = time.perf_counter(), "template text"
        # a name withdrawn by the place check keeps the template: it says why, which the writer is not told
        if (w := c.get_writer()) is not None and not row.get("place_flag"):
            obs["explanation"], why = w.explain(obs)
            if why.startswith("template"):
                log.info("template text kept", extra={"why": why})  # for us; the page only says which text it is
            else:
                note = why
                kind = NOISE_SAID.get(row.get("noise_class")) if obs["fusion"]["bucket"] == "noise" else None
                if (
                    kind and kind not in obs["explanation"]["en"]
                ):  # the writer is not told: a chainsaw must not get lost
                    obs["explanation"]["en"] += f" It is possibly {kind}."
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


def measure(file: dict, obs_id: str) -> tuple[dict, object]:
    """The file's quality and size, and its sound or picture."""
    path = Path(file["path"])
    meta: dict = {**{k: file.get(k) for k in ("media_id", "modality", "original_name")}, "obs_id": obs_id}
    meta["work_dir"] = str(path.parent)
    if file["modality"] == "audio":
        y = load_audio(path)
        return meta | {"quality": audio_quality(y), "duration_s": round(len(y) / 32000, 3)}, y
    img = Image.open(path)
    img.load()
    return meta | {"quality": image_quality(img), "width": img.size[0], "height": img.size[1]}, img


def known_names(listed: list[dict]) -> list[dict]:
    """The store's species, plus the names of the models' own species it lacks. The sample data has made-up species, and
    a name the page cannot show would otherwise be lost."""
    names = yaml.safe_load((ROOT / "backend/config/dashboard.yaml").read_text(encoding="utf-8"))["species"]
    have = {s["key"] for s in listed}
    return listed + [{"key": k, "common": c, "scientific": n} for k, (c, n) in names.items() if k not in have]


def build_live_observation(c: Ctx, p: dict, metas: list[dict], row: dict, signals: list) -> dict:
    """Backend post-steps for a live result: media, ecology, priority, template explanation (06 § 5)."""
    store = c.get_store()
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
    when = datetime.fromisoformat(p["recorded_at"]) if p.get("recorded_at") else datetime.now(IST)
    at = (when if when.tzinfo else when.replace(tzinfo=IST)).isoformat(timespec="seconds")
    media = [
        {**live_media(c, meta, signal, row), "site_id": site["id"], "recorded_at": at}
        for meta, signal in zip(metas, signals, strict=True)
    ]
    photo = next((m["media_id"] for m in media if m["modality"] == "image"), None)
    regions = [{**g, "obs_id": p["obs_id"]} for g in row.get("regions", [])]
    boxes = [{**b, "media_id": photo, "box_id": i} for i, b in enumerate(row.get("boxes", []))]
    sites_all = sites + ([site] if site["id"] == "site_upload" else [])
    bundle = Bundle(
        species=known_names(store.species_raw()),
        sites=sites_all,
        media=media,
        results=[row],
        boxes=boxes,
        regions=regions,
        nearby_records=store.nearby_records(),
    )
    obs = assemble(bundle)["observations"][p["obs_id"]]
    return S.Observation.model_validate(obs).model_dump(mode="json", exclude_none=True)


def place_note(obs: dict) -> str:
    """One line for the live page: what the place and season check found."""
    if obs["fusion"]["bucket"] == "noise":
        return "not needed for noise"
    if obs["site_id"] == "site_upload":
        return "no place given, nothing to compare"
    said = {
        "range_anomaly": "outside its height range",
        "season_anomaly": "unusual month",
        "never_recorded_here": "no records nearby",
    }
    return ", ".join(said[f] for f in obs["ecology"]["flags"] if f in said) or "nothing unusual"


def live_media(c: Ctx, meta: dict, signal, row: dict) -> dict:
    """Write what the page shows of one uploaded file, and describe it."""
    mid, q = meta["media_id"], meta["quality"]
    key = f"live|{mid}"
    m: dict = {"media_id": mid, "modality": meta["modality"]}
    if meta["modality"] == "audio":
        c.writer.mini_spectrogram(mid, signal, key)
        return m | {
            "duration_s": meta["duration_s"],
            "sample_rate": 32000,
            **{k: q[k] for k in ("snr_db", "rain_energy", "wind_energy", "q_audio")},
            "spec_meta": SPEC_META,
            "spectrogram_url": c.writer.spectrogram(mid, signal, key),
            "clip_url": c.writer.clip(mid, signal, key),
        }
    iq = image_quality(signal, [b for b in row.get("boxes", []) if b["label"] == "animal"])
    url, thumb = c.writer.image(mid, signal, key)
    return m | {
        "width": signal.size[0],
        "height": signal.size[1],
        **{k: iq[k] for k in ("blur", "brightness", "ir", "q_image")},
        "occlusion": 0.0,
        "url": url,
        "thumb_url": thumb,
    }
