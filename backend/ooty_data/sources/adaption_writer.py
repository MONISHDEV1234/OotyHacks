"""D8 — Adaption trains the offline writer: once, online. Afterwards it runs in Ollama with no internet.

    prepare → estimate → adapt (credits) → collect → train (credits) → status → fetch

- The rows are made up: facts drawn at random from the *known* species of our models, worded in our own sentences.
  No organiser data, no observation, and none of the species kept unknown for the test is ever sent.
- Every row passes the same check as the live texts, before it is sent and again after Adaption has reworded it.
- `adapt` and `train` spend credits. Each needs its own go-ahead on the command line, given by a person.
"""

from __future__ import annotations

import json
import random
import re
import tarfile
import time
from pathlib import Path

import yaml

from ooty_data.core.config import Config
from ooty_data.explain import HELP, REASON, SYSTEM, check, single_prompt
from ooty_data.sources.base import RunOptions, RunResult

STAGES = ["prepare", "estimate", "adapt", "collect", "train", "status", "fetch"]
BASE = "Qwen/Qwen3.5-4B"  # the same model as qwen3.5:4b in Ollama; Adaption asks for 1,000 rows or more
ROWS, HELD_OUT, LEAST = 1500, 100, 1000
ROOT = Path(__file__).resolve().parents[3]
FAMILIES = "Rhacophoridae Dicroglossidae Ranidae Bufonidae Cervidae Sciuridae Viverridae Gryllidae Cicadidae".split()
PLAIN_NAMES = {"muntiacus": "Muntjac"}
MAP = {"prompt": "prompt", "completion": "completion"}


def known_names() -> list[str]:
    """The species our two models are trained on. The unknown ones stay sealed (RULES § 1.6)."""
    keys: dict[str, None] = {}
    for f in ("audio", "photo"):
        keys |= dict.fromkeys(yaml.safe_load((ROOT / "backend" / "config" / f"{f}.yaml").read_text())["known"])
    return [PLAIN_NAMES.get(k, k.replace("_", " ").capitalize()) for k in keys]


# ---------------------------------------------------------------- made-up rows
def made_up(rng: random.Random, names: list[str]) -> dict:
    """Facts in the form of `explain.facts`, for an observation that never happened."""
    from ooty_data.gold.assemble import band_for

    kind = rng.choice(["known", "unfamiliar", "ambiguous", "noise"])
    if kind == "noise":
        f = {"outcome": "noise or false trigger", "noise_chance": f"{rng.randint(61, 99)}%"}
        if rng.random() < 0.6:
            f["sounds_like"] = rng.choice([["rain"], ["wind"], ["rain", "wind"]])
        return f
    if kind == "known":
        p = rng.randint(50, 99)
        f = {"outcome": "known species", "species": rng.choice(names), "chance": f"{p}%"}
        f["confidence"] = band_for(p / 100)
    elif kind == "unfamiliar":
        f = {
            "outcome": "unfamiliar biological",
            "meaning": "does not match any species the models were trained on",
            "closest_known": rng.choice(names),
            "similarity": f"{rng.randint(5, 61) / 100:.2f}",
            "closest_known_is": "not a match",
        }
        if rng.random() < 0.6:
            f |= {"likely_family": rng.choice(FAMILIES), "family_chance": f"{rng.randint(50, 95)}%"}
    else:
        f = {"outcome": "ambiguous", "reason": rng.choice(list(REASON.values()))}
        if rng.random() < 0.8:
            f["candidates"] = rng.sample(names, 2)
        if rng.random() < 0.8:
            f["would_help"] = rng.sample(list(HELP.values()), rng.randint(1, 2))
    if rng.random() < 0.6:
        t0, f0 = rng.uniform(0, 3), rng.uniform(0.3, 6)
        t1, f1 = t0 + rng.uniform(0.5, 5), f0 + rng.uniform(0.3, 3)
        f["sound_evidence"] = f"{t0:.1f} to {t1:.1f} seconds, {f0:.1f} to {f1:.1f} kHz"
    if rng.random() < 0.5:
        f["photo_evidence"] = "an animal is boxed in the photo"
    if rng.random() < 0.4:
        flags = ["range anomaly", "never recorded here"]
        f["ecology_flags"] = rng.sample(flags, rng.randint(1, len(flags)))
    return f


def worded(f: dict, rng: random.Random) -> str:
    """A true text for these facts, in one of several phrasings."""
    say = rng.choice
    both = " or ".join
    if f["outcome"] == "known species":
        s, p, c = f["species"], f["chance"], f["confidence"]
        a = "an" if s[0].lower() in "aeiou" else "a"
        out = [
            say(
                [
                    f"This is {a} {s}, with a chance of {p} and {c} confidence.",
                    f"The models identified {a} {s}: the chance is {p}, so confidence is {c}.",
                    f"The best match is {a} {s}. The chance is {p}, which is {c} confidence.",
                ]
            )
        ]
    elif f["outcome"] == "unfamiliar biological":
        ck, sim = f["closest_known"], f["similarity"]
        out = [
            say(
                [
                    "This is an unfamiliar animal. It does not match any species the models were trained on.",
                    "An unfamiliar signal: it does not match any species the models were trained on.",
                    "An unfamiliar animal is recorded here. It does not match any species the models were trained on.",
                ]
            ),
            say(
                [
                    f"The closest known species is {ck}, with a similarity of {sim}, which is not a match.",
                    f"{ck} is the closest known species, but at a similarity of {sim} it is not a match.",
                ]
            ),
        ]
        if "likely_family" in f:
            out.append(f"The likely family is {f['likely_family']}, with a chance of {f['family_chance']}.")
    elif f["outcome"] == "ambiguous":
        out = [say([f"This one is ambiguous, because {f['reason']}.", f"This is ambiguous: {f['reason']}."])]
        if "candidates" in f:
            out.append(say([f"It could be {both(f['candidates'])}.", f"The candidates are {both(f['candidates'])}."]))
        if "would_help" in f:
            h = both(f["would_help"])
            out.append(say([f"{h[0].upper()}{h[1:]} would help to decide.", f"To decide, {h} would help."]))
    else:
        p = f["noise_chance"]
        out = [
            say(
                [
                    f"This is noise or a false trigger, with a chance of {p}.",
                    f"The chance that this is noise or a false trigger is {p}.",
                ]
            )
        ]
        if "sounds_like" in f:
            out.append(f"It sounds like {' and '.join(f['sounds_like'])}.")
    more = []
    if "ecology_flags" in f:
        more.append(f"Ecology flag to check: {' and '.join(f['ecology_flags'])}.")
    if "sound_evidence" in f:
        more.append(f"The sound is at {f['sound_evidence']}.")
    if "photo_evidence" in f:
        more.append("The animal is boxed in the photo.")
    text = " ".join(out)
    for m in more:
        if len(re.findall(r"[.!?](?:\s|$)", text)) < 4:
            text += f" {m}"
    return text


def rows(n: int, seed: int = 2026) -> list[dict]:
    rng, names, seen, out = random.Random(seed), known_names(), set(), []  # noqa: S311
    while len(out) < n:
        f = made_up(rng, names)
        key = json.dumps(f, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        text = worded(f, rng)
        if bad := check(text, f, names):
            raise RuntimeError(f"our own sentence fails the check: {bad}: {text}")
        out.append(
            {
                "prompt": single_prompt(f),
                "completion": json.dumps({"text": text}, ensure_ascii=False),
                "facts": f,
                "synthetic": True,
            }
        )
    return out


def usable(prompt: str, completion: str, names: list[str]) -> bool:
    """A row that came back from Adaption: the facts untouched, and the new wording still true."""
    try:
        fact, end = json.JSONDecoder().raw_decode(prompt.split("Facts:\n", 1)[1])
        return prompt == single_prompt(fact) and check(json.loads(completion)["text"], fact, names) == []
    except (IndexError, KeyError, TypeError, ValueError):
        return False


# ---------------------------------------------------------------- the service
def _client():
    try:
        from adaption import Adaption
    except ImportError as e:
        raise RuntimeError("the Adaption package is missing: pip install adaption") from e
    return Adaption()  # reads ADAPTION_API_KEY itself


def _write(path: Path, items: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in items), encoding="utf-8")


def _adapt_request() -> dict:
    return {
        "column_mapping": MAP,
        # the prompt holds the facts, so it must come back unchanged
        "recipe_specification": {
            "recipes": {"prompt_rephrase": False, "deduplication": False, "reasoning_traces": False}
        },
        "brand_controls": {
            "length": "concise",
            "blueprint": SYSTEM + '\nAnswer as JSON with one key, text: {"text": "..."}.',
        },
        "training_type": "instruction_dataset",
    }


def run_stage(
    cfg: Config, stage: str, opts: RunOptions, max_credits: float | None = None, confirm_training: bool = False
) -> RunResult:
    res, folder = RunResult(), cfg.data_dir / "bronze" / "adaption_writer"
    note = folder / "state.json"
    state = json.loads(note.read_text()) if note.exists() else {}

    def keep(**new) -> None:
        state.update(new, at=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        folder.mkdir(parents=True, exist_ok=True)
        note.write_text(json.dumps(state, indent=1))

    def need(key: str, before: str) -> str:
        if key not in state:
            raise RuntimeError(f"run `{before}` first")
        return state[key]

    if stage == "prepare":
        made = rows((opts.limit or ROWS) + HELD_OUT)
        _write(folder / "heldout.jsonl", made[:HELD_OUT])  # never sent: they compare the models afterwards
        _write(
            folder / "rows.jsonl", [{k: r[k] for k in ("prompt", "completion", "synthetic")} for r in made[HELD_OUT:]]
        )
        print(f"{len(made) - HELD_OUT} made-up rows to send, {HELD_OUT} kept back → {folder}")
        return res
    if not cfg.has_env("ADAPTION_API_KEY"):
        raise RuntimeError("ADAPTION_API_KEY not set in .env")
    if stage == "adapt" and max_credits is None:
        raise RuntimeError(
            "adapt spends credits: run `estimate`, then `adapt --max-credits N` with the number you accept"
        )
    if stage == "train" and not confirm_training:
        raise RuntimeError(
            "train spends credits, and the API gives no quote for it: check the price in the Adaption dashboard, "
            "then `train --confirm-training`"
        )
    c = _client()

    if stage in ("estimate", "adapt"):
        if "dataset_id" not in state:
            if not (folder / "rows.jsonl").exists():
                raise RuntimeError("run `prepare` first")
            up = c.datasets.upload_file(folder / "rows.jsonl", name="vana-writer-rows")
            keep(dataset_id=up.dataset_id)
        if stage == "adapt" and "adapt_run" in state:
            raise RuntimeError(f"already started ({state['adapt_run']}): run `collect`")
        q = c.datasets.adapt(state["dataset_id"], estimate=True, **_adapt_request())
        cost = q.estimated_credits_consumed
        print(f"Adaption quotes {cost:g} credits and about {q.estimated_minutes:g} minutes. Nothing started.")
        if stage == "estimate":
            keep(quoted_credits=cost)
            return res
        if cost > max_credits:
            raise RuntimeError(f"the quote ({cost:g}) is above --max-credits {max_credits:g}: nothing was started")
        r = c.datasets.adapt(
            state["dataset_id"],
            job_specification={"idempotency_key": f"vana-{state['dataset_id']}"},
            **_adapt_request(),
        )
        keep(adapt_run=r.run_id, quoted_credits=cost)
        print(f"started {r.run_id}; next: `collect`")
    elif stage == "collect":
        need("adapt_run", "adapt")
        s = c.datasets.get_status(state["dataset_id"])
        if s.status != "succeeded":
            print(f"not finished: {s.status} {s.progress.percent if s.progress else ''}")
            return res
        raw = c.datasets.download(state["dataset_id"], file_format="jsonl").read().decode("utf-8")
        (folder / "adapted_raw.jsonl").write_text(raw, encoding="utf-8")
        back = [json.loads(line) for line in raw.splitlines() if line.strip()]
        names, good = known_names(), []
        cols = [
            (p, q)
            for p, q in (("enhanced_prompt", "enhanced_completion"), ("prompt", "completion"))
            if back and p in back[0] and q in back[0]
        ]
        if not cols:
            raise RuntimeError(f"unexpected columns {sorted(back[0]) if back else 'none'}: see adapted_raw.jsonl")
        p, q = cols[0]
        good = [{"prompt": r[p], "completion": r[q], "synthetic": True} for r in back if usable(r[p], r[q], names)]
        own = [json.loads(x) for x in (folder / "rows.jsonl").read_text(encoding="utf-8").splitlines()]
        have = {r["prompt"] for r in good}
        mixed = good + [r for r in own if r["prompt"] not in have]  # a rejected rewording falls back to our own
        _write(folder / "train.jsonl", mixed)
        keep(adapted_rows=len(back), adapted_passed=len(good), train_rows=len(mixed))
        print(f"{len(good)}/{len(back)} of Adaption's rewordings passed the check; {len(mixed)} rows to train on")
    elif stage == "train":
        if "train_run" in state:
            raise RuntimeError(f"already started ({state['train_run']}): run `status`")
        f = next((x for x in (folder / "train.jsonl", folder / "rows.jsonl") if x.exists()), None)
        if f is None:
            raise RuntimeError("run `prepare` first")
        n = len(f.read_text(encoding="utf-8").splitlines())
        if n < LEAST:
            raise RuntimeError(f"{n} rows; Adaption asks for {LEAST} or more")
        models = {m.id for m in c.autoscientist.list_models().models}
        if BASE not in models:
            raise RuntimeError(f"{BASE} is not offered now: {sorted(models)}")
        up = c.datasets.upload_file(f, name="vana-writer-train", processing_mode="raw", column_mapping=MAP)
        c.datasets.wait_for_completion(up.dataset_id)
        r = c.autoscientist.create(
            dataset_id=up.dataset_id, model=BASE, column_mapping=MAP, idempotency_key=f"vana-{up.dataset_id}",
            hyperparams={"training_type": "lora"},
        )  # fmt: skip
        keep(train_dataset=up.dataset_id, train_run=r.id, trained_on=f.name, base=r.model)
        print(f"training {r.id} on {n} rows of {f.name}; next: `status`")
    elif stage == "status":
        r = c.autoscientist.get(need("train_run", "train"))
        print(f"{r.status}: {r.iterations_completed:g}/{r.max_iterations:g} rounds, best win rate {r.best_win_rate}")
    else:  # fetch
        run = need("train_run", "train")
        r = c.autoscientist.get(run)
        if r.status != "succeeded":
            raise RuntimeError(f"training is {r.status}")
        f = folder / "vana-writer.tar"
        with c.autoscientist.with_streaming_response.download(run) as got:
            got.stream_to_file(f)
        out = cfg.models_dir / "vana-writer"
        with open_any(f) as t:
            t.extractall(out, filter="data")
        keep(fetched=str(out), best_win_rate=r.best_win_rate)
        print(f"{out}: {sorted(p.name for p in out.rglob('*') if p.is_file())}")
    return res


def open_any(path: Path) -> tarfile.TarFile:
    """The docs only say "a compressed tar archive", not which compression."""
    try:
        return tarfile.open(path)
    except tarfile.ReadError as e:
        raise RuntimeError(f"{path} is packed with a method Python cannot open: tar --zstd -xf {path}") from e
