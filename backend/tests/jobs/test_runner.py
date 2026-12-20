import threading
import time

from api.jobs import Busy, JobRunner
from api.state import AppState


class SlowModels:
    def __init__(self):
        self.gate = threading.Event()

    def load(self, **kw):
        pass

    def ready(self):
        return {"ok": True}


def runner(tmp_path, queue_max=2):
    st = AppState(tmp_path / "s.sqlite")
    r = JobRunner(st, SlowModels, queue_max=queue_max)
    return r, st


def wait(st, job, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        j = st.job(job)
        if j["status"] in ("done", "error", "cancelled", "timeout"):
            return j
        time.sleep(0.02)
    raise AssertionError("timeout")


def test_queue_limit_cancel_and_order(tmp_path):
    r, st = runner(tmp_path)
    gate = threading.Event()
    order = []

    def block(ctx, p):
        gate.wait(5)
        order.append(p["n"])
        return None

    r.register("analyze", block)
    r.start()
    wait(st, st.q("SELECT job_id FROM jobs WHERE kind='warmup'")[0]["job_id"])
    a, _ = r.submit("analyze", {"n": 1})
    time.sleep(0.1)  # a is running
    b, _ = r.submit("analyze", {"n": 2})
    c, _ = r.submit("analyze", {"n": 3})
    try:
        r.submit("analyze", {"n": 4})
        raise AssertionError("expected Busy")
    except Busy:
        pass
    assert r.position(c) == 2
    assert r.cancel(b)
    assert st.job(b)["status"] == "cancelled"
    gate.set()
    wait(st, a), wait(st, c)
    assert order == [1, 3]
    r.shutdown()


def test_worker_survives_errors_and_timeout(tmp_path):
    r, st = runner(tmp_path)

    def boom(ctx, p):
        raise RuntimeError("CUDA out of memory")

    def slow(ctx, p):
        ctx.deadline = time.monotonic() + 0.05
        time.sleep(0.1)
        ctx.check()

    r.register("analyze", boom)
    r.register("robustness", slow)
    r.start()
    j = wait(st, r.submit("analyze", {})[0])
    assert j["status"] == "error" and "GPU ran out of memory" in j["error"]
    assert wait(st, r.submit("robustness", {})[0])["status"] == "timeout"
    r.register("analyze", lambda ctx, p: "ok")
    assert wait(st, r.submit("analyze", {})[0])["status"] == "done"
    events = st.events(st.q("SELECT job_id FROM jobs WHERE status='timeout'")[0]["job_id"])
    assert events[-1][1]["status"] == "error"
    r.shutdown()


def test_model_load_failure_reports(tmp_path):
    class Broken:
        def load(self, **kw):
            raise FileNotFoundError("weights missing")

    st = AppState(tmp_path / "s.sqlite")
    r = JobRunner(st, Broken)
    r.start()
    time.sleep(0.2)
    assert not r.models_ready and "weights missing" in r.models_error
    r.shutdown()


def test_stale_jobs_marked_on_restart(tmp_path):
    st = AppState(tmp_path / "s.sqlite")
    st.add_job("job_old", "analyze", {})
    st.update_job("job_old", status="running")
    r = JobRunner(st, SlowModels)
    r.start()
    assert st.job("job_old")["status"] == "error"
    r.shutdown()
