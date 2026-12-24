"""The local writer: a small language model on this machine (Ollama) words what our models decided.

    observation → facts → model → check → shown, or the template text

It never decides anything, never leaves this machine, and never fails a job: whatever goes wrong, the template text
stays. `python -m api.writer try` prints samples and the pass rate; `fill` writes the texts of the stored observations.
"""

from __future__ import annotations

import argparse
import http.client
import json
import logging
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from ooty_data.explain import EXAMPLES, SYSTEM, ask, check, facts, names_of, single_prompt

log = logging.getLogger("ooty.writer")
LOCAL = ("127.0.0.1", "localhost", "::1")
SCHEMA = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}


class WriterError(RuntimeError):
    pass


class Writer:
    def __init__(self, cfg, species: list[str] | None = None):
        self.cfg, self.species = cfg, species or []
        u = urlsplit(cfg.url)
        self.host, self.port = u.hostname or "", u.port or 11434
        self._seen: tuple[float, bool, str] = (-1e9, False, "not checked")
        self._lock = threading.Lock()
        self.rejected: tuple[str, list[str]] | None = None  # the last text that failed, for `try`

    @property
    def source(self) -> str:
        return "adaption_local" if self.cfg.trained_with_adaption else "local"

    # ------------------------------------------------------------ Ollama
    def _call(self, method: str, path: str, body: dict | None = None, timeout: float = 5.0) -> dict:
        """Straight to this machine: http.client uses no proxy and follows no redirect."""
        if self.host not in LOCAL:
            raise WriterError(f"{self.host} is not this machine")
        con = http.client.HTTPConnection(self.host, self.port, timeout=max(timeout, 0.1))
        try:
            con.request(method, path, json.dumps(body) if body else None, {"Content-Type": "application/json"})
            r = con.getresponse()
            data = r.read()
            if r.status != 200:
                raise WriterError(f"Ollama answered {r.status}")
            return json.loads(data)
        except (OSError, http.client.HTTPException, ValueError) as e:
            raise WriterError(f"{type(e).__name__}: {e}") from e
        finally:
            con.close()

    def status(self, max_age_s: float = 15.0) -> tuple[bool, str]:
        """Is the model on this machine? A cloud model that Ollama only forwards does not count."""
        if not self.cfg.enabled:
            return False, "switched off"
        with self._lock:
            at, ok, why = self._seen
            if time.monotonic() - at < max_age_s:
                return ok, why
            try:
                want = self.cfg.model if ":" in self.cfg.model else self.cfg.model + ":latest"
                got = {m["name"]: m for m in self._call("GET", "/api/tags", timeout=1.0).get("models", [])}
                if want not in got:
                    ok, why = False, f"{want} is not installed: ollama pull {want}"
                elif got[want].get("remote_host") or got[want].get("remote_model") or want.endswith("cloud"):
                    ok, why = False, f"{want} runs in the cloud, not here"
                else:
                    ok, why = True, want
            except WriterError as e:
                ok, why = False, f"Ollama is not running ({e})"
            self._seen = (time.monotonic(), ok, why)
            return ok, why

    def warm(self) -> None:
        """Load the model, so the first upload does not wait for it."""
        if self.status()[0]:
            try:
                body = {"model": self.cfg.model, "keep_alive": self.cfg.keep_alive, "options": self._options()}
                self._call("POST", "/api/generate", body, timeout=180)
            except WriterError as e:
                log.warning("writer not warm", extra={"error": str(e)})

    def _options(self) -> dict:
        return {"temperature": 0, "seed": 2026, "num_ctx": 2048, "num_predict": 220}

    def write(self, fact: dict, wrong: tuple[str, list[str]] | None = None, timeout: float | None = None) -> str:
        if self.cfg.trained_with_adaption:  # asked exactly as in its training rows
            chat = [{"role": "user", "content": single_prompt(fact)}]
        else:
            shown, answer = EXAMPLES[fact["outcome"]]
            chat = [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": ask(shown)},
                {"role": "assistant", "content": json.dumps({"text": answer}, ensure_ascii=False)},
                {"role": "user", "content": ask(fact)},
            ]
        if wrong:
            chat += [
                {"role": "assistant", "content": json.dumps({"text": wrong[0]}, ensure_ascii=False)},
                {"role": "user", "content": "Write it again. Problems: " + "; ".join(wrong[1])},
            ]
        body = {
            "model": self.cfg.model,
            "messages": chat,
            "format": SCHEMA,
            "stream": False,
            "think": False,
            "keep_alive": self.cfg.keep_alive,
            "options": self._options(),
        }
        out = self._call("POST", "/api/chat", body, timeout or self.cfg.timeout_s)
        try:
            return " ".join(json.loads(out["message"]["content"])["text"].split())
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            raise WriterError("the model gave no usable text") from e

    # ------------------------------------------------------------ one observation
    def explain(self, obs: dict) -> tuple[dict, str]:
        """(explanation, note). The explanation is the template one unless a text passed the check."""
        old = obs["explanation"]
        ok, why = self.status()
        if not ok:
            return old, f"template: {why}"
        fact, end = facts(obs), time.monotonic() + self.cfg.timeout_s
        wrong = self.rejected = None
        try:
            for _ in range(2):
                left = end - time.monotonic()
                if left < 1:
                    break
                text = self.write(fact, wrong, left)
                problems = check(text, fact, self.species)
                if not problems:
                    return {**old, "en": text, "source": self.source}, f"written offline by {self.cfg.model}"
                wrong = self.rejected = (text, problems)
                log.info("text rejected", extra={"problems": problems})
        except WriterError as e:
            return old, f"template: {e}"
        return old, "template: " + ("; ".join(wrong[1]) if wrong else "out of time")


def _pick(store, demo: Path, n: int) -> list[str]:
    """Hero observations, everything in the inbox, then the highest priorities."""
    import yaml

    from api.store.base import ObsQuery

    heroes = (yaml.safe_load(demo.read_text()) or {}).get("hero_observations") or [] if demo.exists() else []
    inbox = [i["id"] for i in store.inbox_base()]
    items, _, _ = store.list_observations(ObsQuery(sort="priority", limit=n), 0.5)
    ids = [*heroes, *inbox, *(o["id"] for o in items)]
    return [o for o in dict.fromkeys(ids) if store.exists(o)]


def _compare_rows(w: Writer, rows: Path, n: int | None) -> int:
    """First answers only, no second try: this measures the model, not the safety net."""
    from ooty_data.sources.adaption import known_names

    names, good, t0 = known_names(), 0, time.perf_counter()
    todo = [json.loads(line) for line in rows.read_text(encoding="utf-8").splitlines()][:n]
    for r in todo:
        try:
            text = w.write(r["facts"])
            bad = check(text, r["facts"], names)
        except WriterError as e:
            text, bad = "", [str(e)]
        good += not bad
        print(f"\n{'ok ' if not bad else 'BAD'} {text}" + (f"\n    {bad}" if bad else ""))
    print(f"\n{good}/{len(todo)} right on the first answer in {time.perf_counter() - t0:.0f} s ({w.cfg.model})")
    return 0


def main(argv: list[str] | None = None) -> int:
    from api.main import make_store
    from api.settings import load_settings

    ap = argparse.ArgumentParser(prog="python -m api.writer")
    ap.add_argument("do", choices=["try", "fill"])
    ap.add_argument("--n", type=int, default=None, help="try: samples (12); fill: highest priorities (200)")
    ap.add_argument("--model", help="another local model")
    ap.add_argument("--trained", action="store_true", help="--model is the one Adaption trained")
    ap.add_argument("--rows", type=Path, help="try: held-out facts (heldout.jsonl), to compare two models")
    a = ap.parse_args(argv)
    s = load_settings()
    if a.model:
        s.writer.model = a.model
        s.writer.trained_with_adaption = a.trained
    if a.do == "fill" and s.api_mode != "gold":
        print("fill needs the gold data: OOTY_API_MODE=gold")
        return 1
    s.fixtures.render_media = False
    st = make_store(s)
    w = Writer(s.writer, names_of(st.species_raw()))
    ok, why = w.status()
    if not ok:
        print(f"writer not ready: {why}")
        return 1
    w.cfg.timeout_s = max(w.cfg.timeout_s, 120)  # nobody is waiting on stage here
    if a.rows:
        return _compare_rows(w, a.rows, a.n)
    ids = _pick(st, s.path(s.demo_config), a.n or (200 if a.do == "fill" else 60))
    if a.do == "try":  # the same number of each outcome
        by: dict[str, list[str]] = {}
        for o in ids:
            by.setdefault(st.get_observation(o)["fusion"]["bucket"], []).append(o)
        from api.store.base import ObsQuery

        for b in ("known", "unfamiliar", "ambiguous", "noise"):
            more, _, _ = st.list_observations(ObsQuery(bucket=[b], limit=50), 0.5)
            by[b] = list(dict.fromkeys(by.get(b, []) + [o["id"] for o in more]))
        ids = [o for b in by for o in by[b][: max(1, (a.n or 12) // 4)]]
    out = s.path(s.paths.gold_ml) / "explanations"
    good, t0 = 0, time.perf_counter()
    for o in ids:
        obs = st.get_observation(o)
        t = time.perf_counter()
        ex, note = w.explain(obs)
        passed = ex["source"] == w.source and not note.startswith("template")
        good += passed
        if a.do == "try":
            print(f"\n{o} · {obs['fusion']['bucket']} · {time.perf_counter() - t:.1f} s · {note}\n  {ex['en']}")
            if w.rejected:
                print(f"  rejected: {w.rejected[0]}\n            {w.rejected[1]}")
        elif passed:
            out.mkdir(parents=True, exist_ok=True)
            body = {"en": ex["en"], "source": ex["source"], "model": s.writer.model, "facts": facts(obs)}
            (out / f"{o}.json").write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{good}/{len(ids)} passed the check in {time.perf_counter() - t0:.0f} s ({s.writer.model})")
    if a.do == "fill":
        print(f"{out}\nnow run: python -m ooty_data gold")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
