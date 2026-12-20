"""One GPU worker, prioritised job queue, persisted events, SSE fan-out (backend/backendDocs/06)."""

from __future__ import annotations

import asyncio
import itertools
import logging
import queue
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from api.state import AppState, now

log = logging.getLogger("ooty.jobs")

PRIORITY = {"analyze": 0, "robustness": 0, "discovery": 1, "discovery_register": 1, "retrain": 2, "warmup": -1}
TIMEOUT_S = {"analyze": 60, "robustness": 10, "discovery": 30, "discovery_register": 10, "retrain": 120, "warmup": 90}
INTERACTIVE = {"analyze", "robustness"}
STUCK_GRACE_S = 15
TERMINAL = {"done", "error", "cancelled", "timeout"}


class Busy(Exception):
    pass


class JobCancelled(Exception):
    pass


class JobTimeout(Exception):
    pass


@dataclass(order=True)
class _Item:
    priority: int
    seq: int
    job_id: str = field(compare=False)
    kind: str = field(compare=False)
    params: dict = field(compare=False)


@dataclass
class JobContext:
    job_id: str
    kind: str
    deadline: float
    runner: JobRunner

    def check(self) -> None:
        if self.job_id in self.runner._cancelled:
            raise JobCancelled()
        if time.monotonic() > self.deadline:
            raise JobTimeout()

    def emit(self, stage: str, status: str, **kw) -> None:
        self.runner.emit(
            self.job_id,
            {"job": self.job_id, "stage": stage, "status": status, **{k: v for k, v in kw.items() if v is not None}},
        )


Handler = Callable[[JobContext, dict], str | None]


class JobRunner:
    def __init__(
        self, state: AppState, models_factory: Callable[[], object], queue_max: int = 5, load_kwargs: dict | None = None
    ):
        self.state = state
        self.models_factory = models_factory
        self.load_kwargs = load_kwargs or {}
        self.queue_max = queue_max
        self.handlers: dict[str, Handler] = {}
        self.models = None
        self.models_ready = False
        self.models_error: str | None = None
        self._q: queue.PriorityQueue[_Item] = queue.PriorityQueue()
        self._seq = itertools.count()
        self._queued: dict[str, _Item] = {}
        self._cancelled: set[str] = set()
        self._subs: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}
        self._lock = threading.Lock()
        self._running: tuple[str, float] | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="gpu-worker", daemon=True)

    # ------------------------------------------------------------ lifecycle
    def start(self) -> None:
        n = self.state.fail_stale_jobs()
        if n:
            log.warning("marked %d stale jobs as error (server restarted)", n)
        self._thread.start()
        self.submit("warmup", {})

    def shutdown(self, timeout: float = 5.0) -> None:
        self._stop.set()
        self._q.put(_Item(-99, next(self._seq), "", "_stop", {}))
        self._thread.join(timeout)

    def register(self, kind: str, handler: Handler) -> None:
        self.handlers[kind] = handler

    # ------------------------------------------------------------ queue
    def submit(self, kind: str, params: dict) -> tuple[str, int]:
        with self._lock:
            if kind in INTERACTIVE and sum(1 for i in self._queued.values() if i.kind in INTERACTIVE) >= self.queue_max:
                raise Busy()
            job_id = f"job_{uuid.uuid4().hex[:12]}"
            item = _Item(PRIORITY.get(kind, 1), next(self._seq), job_id, kind, params)
            self.state.add_job(job_id, kind, {k: v for k, v in params.items() if not k.startswith("_")})
            self._queued[job_id] = item
            self._q.put(item)
        return job_id, self.position(job_id) or 0

    def position(self, job_id: str) -> int | None:
        with self._lock:
            item = self._queued.get(job_id)
            if item is None:
                return None
            ahead = sorted(self._queued.values())
            return ahead.index(item) + (1 if self._running else 0)

    def queue_length(self) -> int:
        with self._lock:
            return len(self._queued)

    def cancel(self, job_id: str) -> bool:
        job = self.state.job(job_id)
        if not job or job["status"] in TERMINAL:
            return False
        self._cancelled.add(job_id)
        with self._lock:
            if job_id in self._queued:
                self._queued.pop(job_id)
                self._finish(job_id, "cancelled", error="cancelled before start")
        return True

    def worker_state(self) -> str:
        if not self._thread.is_alive():
            return "stopped"
        if self._running is None:
            return "idle"
        job_id, started = self._running
        kind = (self.state.job(job_id) or {}).get("kind", "analyze")
        return "stuck" if time.monotonic() - started > TIMEOUT_S.get(kind, 60) + STUCK_GRACE_S else "busy"

    # ------------------------------------------------------------ events
    def emit(self, job_id: str, event: dict) -> int:
        seq = self.state.add_event(job_id, event)
        for loop, q in list(self._subs.get(job_id, [])):
            loop.call_soon_threadsafe(q.put_nowait, (seq, event))
        return seq

    def subscribe(self, job_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._subs.setdefault(job_id, []).append((asyncio.get_running_loop(), q))
        return q

    def unsubscribe(self, job_id: str, q: asyncio.Queue) -> None:
        self._subs[job_id] = [s for s in self._subs.get(job_id, []) if s[1] is not q]
        if not self._subs[job_id]:
            self._subs.pop(job_id, None)

    # ------------------------------------------------------------ worker
    def _finish(self, job_id: str, status: str, error: str | None = None, result_ref: str | None = None) -> None:
        self.state.update_job(job_id, status=status, error=error, result_ref=result_ref, finished_at=now())
        if status != "done":
            msg = {"cancelled": "Cancelled.", "timeout": "The job took too long and was stopped."}.get(status, error)
            self.emit(job_id, {"job": job_id, "stage": "done", "status": "error", "detail": msg or "failed"})

    def _loop(self) -> None:
        try:
            self.models = self.models_factory()
            self.models.load(**self.load_kwargs)
        except Exception as e:  # noqa: BLE001
            self.models_error = f"{type(e).__name__}: {e}"
            log.exception("model load failed")
        while not self._stop.is_set():
            item = self._q.get()
            if item.kind == "_stop":
                break
            with self._lock:
                if self._queued.pop(item.job_id, None) is None:
                    continue  # cancelled while queued
            self._run(item)

    def _run(self, item: _Item) -> None:
        job_id, kind = item.job_id, item.kind
        self._running = (job_id, time.monotonic())
        self.state.update_job(job_id, status="running", started_at=now())
        ctx = JobContext(job_id, kind, time.monotonic() + TIMEOUT_S.get(kind, 60), self)
        try:
            if kind == "warmup":
                self._warmup(ctx)
                self._finish(job_id, "done")
            else:
                if self.models is None or not self.models_ready:
                    raise RuntimeError("models are not ready")
                handler = self.handlers[kind]
                ref = handler(ctx, item.params)
                self._finish(job_id, "done", result_ref=ref)
        except JobCancelled:
            self._finish(job_id, "cancelled")
        except JobTimeout:
            self._finish(job_id, "timeout")
        except Exception as e:  # noqa: BLE001
            user_msg = str(e) if type(e).__name__ == "ModelError" else _friendly(e)
            log.exception("job %s (%s) failed", job_id, kind)
            self._finish(job_id, "error", error=user_msg)
        finally:
            self._cancelled.discard(job_id)
            self._running = None

    def _warmup(self, ctx: JobContext) -> None:
        if self.models is None:
            raise RuntimeError(self.models_error or "models failed to load")
        ok = self.models.ready().get("ok", False)
        warm = getattr(self.models, "warmup", None)
        if callable(warm):
            warm()
        self.models_ready = bool(ok)


def _friendly(e: Exception) -> str:
    text = str(e).lower()
    if "out of memory" in text:
        return "The GPU ran out of memory; try a shorter clip."
    return "Analysis failed. The team can find details in the server log."
