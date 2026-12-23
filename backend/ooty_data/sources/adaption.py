"""D8 — explanations written with Adaption's Adaptive Data (docs/dataExtraction/sources/D8-adaption-corpora.md).

One run is one folder, data/bronze/adaption/<run>/. The steps, in order:

  prepare   local   choose the observations and write the file that would be sent
  upload    sends   needs --approve; costs nothing
  estimate  free    the exact price of this run, and nothing starts
  start     spends  needs --approve and --max-credits; refuses if the estimate is higher
  collect   free    download the texts and Adaption's own before/after quality score
  check     local   keep only the texts whose every claim is in the facts; store them for the dashboard

Nothing leaves this computer without --approve. `check` can be repeated at any time, for example after a new export.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from ooty_data.core.config import Config
from ooty_data.core.log import utc_now_iso
from ooty_data.gold import explain as X
from ooty_data.io import read_json, read_parquet, write_json

SDK = "adaption==0.21.0"
STAGES = ("prepare", "upload", "estimate", "start", "collect", "check")
MAPPING = {"prompt": "prompt", "completion": "completion"}
# Both would break our texts: near-duplicate removal deletes observations that look alike, and rewritten prompts can
# lose a fact. Reasoning traces only add cost.
RECIPES = {"prompt_rephrase": False, "deduplication": False, "reasoning_traces": False}


class AdaptionStop(RuntimeError):
    """A step that must not go on: no approval, no key, too expensive or out of order."""


# ------------------------------------------------------------------ files
def _root(cfg: Config) -> Path:
    return cfg.bronze_dir / "adaption"


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def _state(folder: Path) -> dict:
    p = folder / "state.json"
    if not p.exists():
        raise AdaptionStop(f"Run '{folder.name}' does not exist yet: start with `adaption prepare --run {folder.name}`")
    return read_json(p)


def _save(folder: Path, state: dict, step: str, **values: Any) -> None:
    state.update(values)
    state.setdefault("history", []).append({"step": step, "at": utc_now_iso(), **values})
    write_json(folder / "state.json", state)


def _observations(cfg: Config) -> list[tuple[dict, dict]]:
    """(observation, its facts) for everything on the dashboard."""
    app = cfg.gold_dir / "app"
    place = {s["id"]: s["name"] for s in read_parquet(app / "sites.parquet")}
    obs = [r["obs_json"] for r in read_parquet(app / "observations.parquet")]
    obs = [json.loads(o) if isinstance(o, str) else o for o in obs]
    return [(o, X.facts(o, place.get(o["site_id"]))) for o in obs]


def _texts(cfg: Config) -> dict[str, dict]:
    return {t["facts_hash"]: t for t in _read_jsonl(_root(cfg) / "texts.jsonl")}


# ------------------------------------------------------------------ local steps
def _spread(items: list[dict], limit: int | None) -> list[dict]:
    """Every kind of observation in turn, so that a small first batch also shows the rare and difficult ones."""
    groups = defaultdict(list)
    for it in sorted(items, key=lambda x: x["facts_hash"]):
        f = it["facts"]
        groups[(f["bucket"], f["evidence"], "place" in f, bool(f.get("warnings")))].append(it)
    queues = [groups[k] for k in sorted(groups)]
    random.Random(2026).shuffle(queues)
    out = []
    while any(queues):
        out += [q.pop(0) for q in queues if q]
    return out[:limit]


def prepare(cfg: Config, folder: Path, lang: str, limit: int | None = None) -> dict:
    if (folder / "state.json").exists() and _state(folder).get("dataset_id"):
        raise AdaptionStop(f"Run '{folder.name}' was already uploaded; choose another --run name")
    texts = _texts(cfg)
    items = []
    if lang == "en":
        for obs, f in _observations(cfg):
            # the text the dashboard shows today is the "before" of Adaption's quality score
            before = obs["explanation"]["en"]
            items.append({"facts_hash": X.facts_hash(f), "facts": f, "prompt": X.prompt_en(f), "completion": before})
        items = [it for it in items if it["facts_hash"] not in texts]
    else:
        for h, t in texts.items():
            if not t.get("ta"):
                items.append(
                    {"facts_hash": h, "facts": t["facts"], "en": t["en"], "prompt": X.prompt_ta(t["facts"], t["en"])}
                )
    unique = {it["prompt"]: it for it in reversed(items)}  # the same facts need only one text
    chosen = _spread(list(unique.values()), limit)
    if not chosen:
        raise AdaptionStop("Nothing to write: every observation already has a checked text in this language")
    send = [{k: it[k] for k in ("prompt", "completion") if k in it} for it in chosen]
    _write_jsonl(folder / "input.jsonl", send)
    _write_jsonl(folder / "facts.jsonl", [{k: v for k, v in it.items() if k != "completion"} for it in chosen])
    state = {"run": folder.name, "lang": lang, "rows": len(send), "input_sha256": _sha(folder / "input.jsonl")}
    _save(folder, state, "prepare")
    return {"rows": len(send), "left": len(unique) - len(send), "file": str(folder / "input.jsonl")}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _answers(folder: Path) -> dict[str, str]:
    """Generated text by prompt. Our prompts are unique and are sent unchanged, so they are the key."""
    out = {}
    for r in _read_jsonl(folder / "output.jsonl"):
        text = r.get("enhanced_completion")
        for k in ("original_prompt", "enhanced_prompt", "prompt"):
            if text and r.get(k):
                out.setdefault(" ".join(str(r[k]).split()), str(text).strip())
    return out


def check(cfg: Config) -> dict:
    known = [s["species_json"] for s in read_parquet(cfg.gold_dir / "app" / "species.parquet")]
    known = [(json.loads(s) if isinstance(s, str) else s)["common"] for s in known]
    folders = [p.parent for p in sorted(_root(cfg).glob("*/state.json")) if (p.parent / "output.jsonl").exists()]
    runs = sorted(((_state(p), p) for p in folders), key=lambda x: (x[0]["lang"] != "en", x[1].name))
    texts: dict[str, dict] = {}
    refused, counts = [], Counter()
    for state, folder in runs:
        lang, answers = state["lang"], _answers(folder)
        for row in _read_jsonl(folder / "facts.jsonl"):
            h, f = row["facts_hash"], row["facts"]
            text = answers.get(" ".join(row["prompt"].split()))
            counts[f"{lang}_sent"] += 1
            if not text:
                counts[f"{lang}_no_answer"] += 1
                continue
            if lang == "en":
                why = X.check_en(text, f, known)
            elif texts.get(h, {}).get("en") != row["en"]:
                why = ["the English text has changed since"]
            else:
                why = X.check_ta(text, row["en"], f)
            if why:
                counts[f"{lang}_refused"] += 1
                refused.append({"run": folder.name, "lang": lang, "facts_hash": h, "text": text, "why": why})
                continue
            counts[f"{lang}_accepted"] += 1
            if lang == "en":
                texts[h] = {
                    "facts_hash": h,
                    "facts": f,
                    "en": text,
                    "synthetic": True,
                    "dataset_en": state["dataset_id"],
                }
            else:
                texts[h] |= {"ta": text, "dataset_ta": state["dataset_id"]}
    root = _root(cfg)
    _write_jsonl(root / "texts.jsonl", list(texts.values()))
    _write_jsonl(root / "refused.jsonl", refused)

    out = cfg.gold_dir / "ml" / "explanations"
    out.mkdir(parents=True, exist_ok=True)
    for p in out.glob("obs_*.json"):
        p.unlink()
    shown = Counter()
    for obs, f in _observations(cfg):
        t = texts.get(X.facts_hash(f))
        shown["observations"] += 1
        if t:
            keep = {k: t[k] for k in ("facts_hash", "en", "ta", "synthetic", "dataset_en", "dataset_ta") if k in t}
            write_json(out / f"{obs['id']}.json", {**keep, "source": "adaption"})
            shown["with_text"] += 1
            shown["with_tamil"] += "ta" in t
    quality = _quality(runs)
    report = {**(quality or {}), "checked_at": utc_now_iso(), "texts": dict(counts), "shown": dict(shown)}
    write_json(root / "adaptive_report.json", report)
    return report


def _quality(runs: list[tuple[dict, Path]]) -> dict | None:
    """Adaption's own score (0–10) of the largest English run, as 0–1 for the Data health page."""
    scored = [s for s, _ in runs if s["lang"] == "en" and (s.get("quality") or {}).get("score_after") is not None]
    scored = [s for s in scored if s["quality"].get("score_before") is not None]
    if not scored:
        return None
    s = max(scored, key=lambda x: x["rows"])
    q = s["quality"]
    return {
        "before": q["score_before"] / 10,
        "after": q["score_after"] / 10,
        "metric": f"Adaption quality score of {s['rows']} explanation texts",
    }


# ------------------------------------------------------------------ steps that use the network
def _client(cfg: Config):
    if not cfg.has_env("ADAPTION_API_KEY"):
        raise AdaptionStop("ADAPTION_API_KEY is not set in .env")
    try:
        from adaption import Adaption
    except ImportError as e:
        raise AdaptionStop(f"The Adaption package is missing: pip install {SDK}") from e
    return Adaption(api_key=cfg.env("ADAPTION_API_KEY"))


def _settings(state: dict) -> dict:
    """The same settings for the estimate and the real run."""
    lang = state["lang"]
    return {
        "column_mapping": MAPPING if lang == "en" else {"prompt": "prompt"},
        "training_type": "instruction_dataset",
        "recipe_specification": {"recipes": RECIPES},
        "brand_controls": {
            "length": "concise",
            "hallucination_mitigation": False,  # this is a web search: it would bring in facts we did not send
            "blueprint": X.INSTRUCTIONS if lang == "en" else X.TAMIL_INSTRUCTIONS,
        },
    }


def _need(state: dict, key: str, step: str) -> str:
    if not state.get(key):
        raise AdaptionStop(f"Run '{state['run']}': do the step '{step}' first")
    return state[key]


def upload(folder: Path, client, approve: bool) -> dict:
    state = _state(folder)
    if state.get("dataset_id"):
        return {"dataset_id": state["dataset_id"], "note": "already uploaded"}
    path = folder / "input.jsonl"
    if not approve:
        raise AdaptionStop(f"This sends {state['rows']} rows to Adaption. Read {path} first, then add --approve")
    if _sha(path) != state["input_sha256"]:
        raise AdaptionStop("input.jsonl has changed since `prepare`; run `prepare` again")
    r = client.datasets.upload_file(path, name=f"shola-explanations-{folder.name}")
    _save(folder, state, "upload", dataset_id=r.dataset_id)
    return {"dataset_id": r.dataset_id, "rows": state["rows"]}


def estimate(folder: Path, client) -> dict:
    state = _state(folder)
    r = client.datasets.adapt(_need(state, "dataset_id", "upload"), estimate=True, **_settings(state))
    out = {"credits": r.estimated_credits_consumed, "minutes": r.estimated_minutes}
    _save(folder, state, "estimate", estimate=out)
    return out


def start(folder: Path, client, approve: bool, max_credits: float | None) -> dict:
    state = _state(folder)
    dataset = _need(state, "dataset_id", "upload")
    if state.get("run_id"):
        return {"run_id": state["run_id"], "note": "already started"}
    if not approve or max_credits is None:
        raise AdaptionStop("This spends credits. Run `estimate`, then add --approve and --max-credits N")
    cost = estimate(folder, client)["credits"]
    if cost > max_credits:
        raise AdaptionStop(
            f"The estimate is {cost} credits, more than --max-credits {max_credits}. Nothing was started"
        )
    state = _state(folder)
    # the key makes a repeated call after a lost connection return the first run instead of paying twice
    job = {"idempotency_key": f"{folder.name}-{state['input_sha256'][:16]}"}
    r = client.datasets.adapt(dataset, job_specification=job, **_settings(state))
    _save(folder, state, "start", run_id=r.run_id, credits=r.estimated_credits_consumed)
    return {"run_id": r.run_id, "credits": r.estimated_credits_consumed, "minutes": r.estimated_minutes}


def collect(folder: Path, client) -> dict:
    state = _state(folder)
    _need(state, "run_id", "start")
    dataset = state["dataset_id"]
    s = client.datasets.get_status(dataset)
    if s.status not in ("succeeded", "failed"):
        return {"status": s.status, "percent": s.progress.percent if s.progress else None}
    if not (folder / "output.jsonl").exists():
        client.datasets.download(dataset, file_format="jsonl").write_to_file(folder / "output.jsonl")
    ev = client.datasets.get_evaluation(dataset)
    if ev.quality:
        _save(folder, state, "collect", quality=ev.quality.model_dump(exclude_none=True))
    error = s.error_data.message if s.error_data else None
    return {
        "status": s.status,
        "rows": len(_read_jsonl(folder / "output.jsonl")),
        "quality": state.get("quality") or f"evaluation {ev.status}",
        **({"error": error} if error else {}),
    }


def run_stage(
    cfg: Config,
    stage: str,
    run: str = "en-1",
    lang: str = "en",
    limit: int | None = None,
    approve: bool = False,
    max_credits: float | None = None,
) -> dict:
    folder = _root(cfg) / run
    if stage == "prepare":
        return prepare(cfg, folder, lang, limit)
    if stage == "check":
        return check(cfg)
    if stage == "upload":
        if not approve:  # say what would be sent before asking for the key
            return upload(folder, None, False)
        return upload(folder, _client(cfg), True)
    if stage == "estimate":
        return estimate(folder, _client(cfg))
    if stage == "start":
        return start(folder, _client(cfg), approve, max_credits)
    if stage == "collect":
        return collect(folder, _client(cfg))
    raise ValueError(stage)
