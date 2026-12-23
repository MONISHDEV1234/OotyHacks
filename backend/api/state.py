"""SQLite app state (backend/backendDocs/05 § 2): everything a user changes during the demo.

One connection, WAL mode, guarded by a lock (used from request handlers and the GPU worker).
Never writes to gold or silver. Reset only by hand: `python -m api.state reset`.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
MIGRATIONS = Path(__file__).parent / "migrations"


def robustness_key(gold_version: str, request: dict) -> str:
    """Cache key for a robustness request: gold version + the request with defaults made explicit."""
    req = {
        "obs_id": request["obs_id"],
        "snr_db": request.get("snr_db"),
        "noise_kind": request.get("noise_kind") or "rain",
        "blur_sigma": request.get("blur_sigma") or 0,
        "drop": sorted(request.get("drop") or []),
        "remove_location": bool(request.get("remove_location")),
    }
    raw = gold_version + "|" + json.dumps(req, sort_keys=True)
    return hashlib.sha1(raw.encode(), usedforsecurity=False).hexdigest()


def now() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


class AppState:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA busy_timeout=3000")
        self.migrate()

    def migrate(self) -> int:
        with self.lock:
            current = self.db.execute("PRAGMA user_version").fetchone()[0]
            files = sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"))
            for f in files:
                n = int(f.name[:3])
                if n > current:
                    self.db.executescript("BEGIN;" + f.read_text() + f"; PRAGMA user_version={n}; COMMIT;")
                    current = n
            return current

    def close(self) -> None:
        with self.lock:
            self.db.close()

    def q(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def x(self, sql: str, args: tuple = ()) -> int:
        with self.lock:
            cur = self.db.execute(sql, args)
            return cur.lastrowid or cur.rowcount

    # ------------------------------------------------------------ inbox / reviews
    def statuses(self) -> dict[str, dict]:
        return {r["item_id"]: dict(r) for r in self.q("SELECT * FROM inbox_status")}

    def status_of(self, item_id: str) -> dict | None:
        r = self.q("SELECT * FROM inbox_status WHERE item_id=?", (item_id,))
        return dict(r[0]) if r else None

    def set_status(self, item_id: str, status: str | None, note: str | None, by: str | None) -> dict:
        with self.lock:
            cur = self.status_of(item_id) or {"status": "new", "note": None, "updated_by": None}
            self.x(
                "INSERT INTO inbox_status(item_id,status,note,updated_by,updated_at) VALUES(?,?,?,?,?) "
                "ON CONFLICT(item_id) DO UPDATE SET status=excluded.status, note=excluded.note, "
                "updated_by=excluded.updated_by, updated_at=excluded.updated_at",
                (
                    item_id,
                    status or cur["status"],
                    note if note is not None else cur["note"],
                    by if by is not None else cur["updated_by"],
                    now(),
                ),
            )
            return self.status_of(item_id)  # type: ignore[return-value]

    def manual_items(self) -> list[dict]:
        return [
            {**dict(r), "obs_ids": json.loads(r["obs_ids"])}
            for r in self.q("SELECT * FROM manual_items ORDER BY created_at")
        ]

    def add_manual(self, title: str, note: str | None, obs_ids: list[str]) -> str:
        with self.lock:
            n = self.q("SELECT COUNT(*) AS n FROM manual_items")[0]["n"] + 1
            item_id = f"man_{n:03d}"
            self.x("INSERT INTO manual_items VALUES(?,?,?,?,?)", (item_id, title, note, json.dumps(obs_ids), now()))
            return item_id

    # ------------------------------------------------------------ feedback
    def add_feedback(self, obs_id: str, action: str, species_key: str | None) -> int:
        return self.x(
            "INSERT INTO feedback(obs_id,action,species_key,created_at) VALUES(?,?,?,?)",
            (obs_id, action, species_key, now()),
        )

    def unused_feedback(self) -> list[dict]:
        return [dict(r) for r in self.q("SELECT * FROM feedback WHERE used_in_retrain IS NULL ORDER BY id")]

    def mark_feedback_used(self, ids: list[int], job_id: str) -> None:
        with self.lock:
            for i in ids:
                self.x("UPDATE feedback SET used_in_retrain=? WHERE id=?", (job_id, i))

    # ------------------------------------------------------------ jobs
    def add_job(self, job_id: str, kind: str, params: dict) -> None:
        self.x(
            "INSERT INTO jobs(job_id,kind,status,params,created_at) VALUES(?,?,?,?,?)",
            (job_id, kind, "queued", json.dumps(params), now()),
        )

    def update_job(self, job_id: str, **fields) -> None:
        if not fields:
            return
        cols = ", ".join(f"{k}=?" for k in fields)
        self.x(f"UPDATE jobs SET {cols} WHERE job_id=?", (*fields.values(), job_id))  # noqa: S608 (keys are ours)

    def job(self, job_id: str) -> dict | None:
        r = self.q("SELECT * FROM jobs WHERE job_id=?", (job_id,))
        return dict(r[0]) if r else None

    def add_event(self, job_id: str, event: dict) -> int:
        with self.lock:
            seq = self.q("SELECT COALESCE(MAX(seq),0)+1 AS s FROM job_events WHERE job_id=?", (job_id,))[0]["s"]
            self.x("INSERT INTO job_events VALUES(?,?,?)", (job_id, seq, json.dumps(event)))
            return seq

    def events(self, job_id: str, after: int = 0) -> list[tuple[int, dict]]:
        return [
            (r["seq"], json.loads(r["event"]))
            for r in self.q("SELECT seq,event FROM job_events WHERE job_id=? AND seq>? ORDER BY seq", (job_id, after))
        ]

    def fail_stale_jobs(self) -> int:
        return self.x(
            "UPDATE jobs SET status='error', error='server restarted', finished_at=? "
            "WHERE status IN ('running','queued')",
            (now(),),
        )

    # ------------------------------------------------------------ live observations, probes, robustness
    def put_live(self, obs_id: str, job_id: str, payload: dict) -> None:
        self.x("INSERT OR REPLACE INTO live_observations VALUES(?,?,?,?)", (obs_id, job_id, json.dumps(payload), now()))

    def live(self, obs_id: str) -> dict | None:
        r = self.q("SELECT payload FROM live_observations WHERE obs_id=?", (obs_id,))
        return json.loads(r[0]["payload"]) if r else None

    def next_live_id(self) -> str:
        n = self.q("SELECT COUNT(*) AS n FROM live_observations")[0]["n"] + 1
        return f"obs_live_{n}"

    def add_probe(self, probe: dict, status: str) -> None:
        self.x(
            "INSERT INTO probes VALUES(?,?,?,?,?,?,?,?)",
            (
                probe["probe_id"],
                probe["name"],
                json.dumps(probe["positives"]),
                json.dumps(probe["negatives"]),
                probe.get("threshold"),
                probe.get("val_auc"),
                status,
                now(),
            ),
        )

    def update_probe(self, probe_id: str, **fields) -> None:
        cols = ", ".join(f"{k}=?" for k in fields)
        self.x(f"UPDATE probes SET {cols} WHERE probe_id=?", (*fields.values(), probe_id))  # noqa: S608

    def probe(self, probe_id: str) -> dict | None:
        r = self.q("SELECT * FROM probes WHERE probe_id=?", (probe_id,))
        if not r:
            return None
        d = dict(r[0])
        d["positives"], d["negatives"] = json.loads(d["positives"]), json.loads(d["negatives"])
        return d

    def probes(self) -> list[dict]:
        return [self.probe(r["probe_id"]) for r in self.q("SELECT probe_id FROM probes ORDER BY created_at")]  # type: ignore[misc]

    def set_detections(self, probe_id: str, dets: list[tuple[str, float]]) -> None:
        with self.lock:
            self.x("DELETE FROM probe_detections WHERE probe_id=?", (probe_id,))
            for oid, s in dets:
                self.x("INSERT INTO probe_detections VALUES(?,?,?)", (probe_id, oid, s))

    def detections(self, probe_id: str) -> list[tuple[str, float]]:
        return [
            (r["obs_id"], r["score"])
            for r in self.q(
                "SELECT obs_id,score FROM probe_detections WHERE probe_id=? ORDER BY score DESC", (probe_id,)
            )
        ]

    def register_class(self, species_key: str, probe_id: str, name: str) -> None:
        self.x("INSERT OR REPLACE INTO registered_classes VALUES(?,?,?,?)", (species_key, probe_id, name, now()))

    def put_robustness(
        self, result_id: str, obs_id: str, request: dict, payload: dict, cache_key: str | None = None
    ) -> None:
        self.x(
            "INSERT OR REPLACE INTO robustness_results(result_id, obs_id, request, payload, created_at, cache_key)"
            " VALUES(?,?,?,?,?,?)",
            (result_id, obs_id, json.dumps(request), json.dumps(payload), now(), cache_key),
        )

    def robustness_by_key(self, cache_key: str) -> dict | None:
        r = self.q(
            "SELECT payload FROM robustness_results WHERE cache_key=? ORDER BY created_at DESC LIMIT 1", (cache_key,)
        )
        return json.loads(r[0]["payload"]) if r else None

    def robustness(self, result_id: str) -> dict | None:
        r = self.q("SELECT payload FROM robustness_results WHERE result_id=?", (result_id,))
        return json.loads(r[0]["payload"]) if r else None

    def reset(self) -> None:
        with self.lock:
            for t in (
                "inbox_status",
                "manual_items",
                "feedback",
                "probe_detections",
                "registered_classes",
                "probes",
                "job_events",
                "jobs",
                "live_observations",
                "robustness_results",
            ):
                self.x(f"DELETE FROM {t}")  # noqa: S608


def main(argv: list[str]) -> int:
    from api.settings import get_settings

    if argv[:1] != ["reset"]:
        print("usage: python -m api.state reset")
        return 2
    s = get_settings()
    path = s.path(s.paths.state_db)
    if input(f"Delete all inbox statuses, notes, feedback, probes and jobs in {path}? Type yes: ").strip() != "yes":
        print("cancelled")
        return 1
    AppState(path).reset()
    print("state reset")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
