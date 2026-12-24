"""GoldStore: reads data/gold/app (backend/backendDocs/04 § 2, 05 § 1). Observations are queried with DuckDB over
Parquet (read-only); the small tables are loaded into memory once per gold version."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

from api.store.base import ObsQuery, decode_cursor, encode_cursor
from ooty_data.gold.assemble import trends as build_trends
from ooty_data.io import read_json, read_parquet

SORT_COL = {"time": "recorded_at", "priority": "COALESCE(priority_score, -1.0)", "confidence": "COALESCE(p, -1.0)"}
PRESENT_COL = {"audio": "audio_present", "image": "image_present", "tabular": "tabular_present"}


class GoldNotBuilt(RuntimeError):
    pass


class GoldStore:
    kind = "gold"

    def __init__(self, app_dir: Path, threads: int = 4, memory_limit: str = "2GB"):
        self.dir = Path(app_dir)
        man = self.dir / "manifest.json"
        if not man.exists():
            raise GoldNotBuilt(f"{man} not found: run `python -m ooty_data gold` first (or use OOTY_API_MODE=fixtures)")
        self.manifest = read_json(man)
        self.manifest_mtime = man.stat().st_mtime
        self._version = f"gold-{self.manifest.get('ml_registry_hash', 'x')}-{int(self.manifest_mtime)}"
        self.con = duckdb.connect(":memory:", config={"threads": threads, "memory_limit": memory_limit})
        obs_path = str((self.dir / "observations.parquet").resolve()).replace("'", "''")
        self.con.execute(f"CREATE VIEW observations AS SELECT * FROM read_parquet('{obs_path}')")
        self._clusters = {r["id"]: r["cluster_json"] for r in read_parquet(self.dir / "clusters.parquet")}
        self._inbox = [
            r["item_json"] for r in sorted(read_parquet(self.dir / "inbox.parquet"), key=lambda r: r["rank"])
        ]
        self._soundscapes = {r["id"]: r["soundscape_json"] for r in read_parquet(self.dir / "soundscapes.parquet")}
        self._sites = read_parquet(self.dir / "sites.parquet")
        self._species = [r["species_json"] for r in read_parquet(self.dir / "species.parquet")]
        self._species_raw = [r["raw_json"] for r in read_parquet(self.dir / "species_raw.parquet")]
        self._nearby = {
            (r["species_key"], r["site_id"]): r["records"] for r in read_parquet(self.dir / "nearby.parquet")
        }
        self._map = read_json(self.dir / "map.json")
        self._trends = read_json(self.dir / "trends.json")
        self._metrics = read_json(self.dir / "metrics.json")
        self._health = read_json(self.dir / "data_health.json")
        self._licences = read_json(self.dir / "licences.json") if (self.dir / "licences.json").exists() else {}
        self._pulse = read_json(self.dir / "pulse.json") if (self.dir / "pulse.json").exists() else []
        self._candidates = read_json(self.dir / "candidates.json") if (self.dir / "candidates.json").exists() else []
        self._count_cache: dict[tuple, int] = {}

    def _cur(self):
        return self.con.cursor()  # one cursor per call: safe across request threads

    def version(self) -> str:
        return self._version

    def close(self) -> None:
        self.con.close()

    # ---------------------------------------------------------- observations
    def _where(self, q: ObsQuery, tau_conflict: float) -> tuple[str, list]:
        w, a = [], []
        if q.bucket:
            w.append(f"bucket IN ({','.join('?' * len(q.bucket))})")
            a += q.bucket
        if q.modality:
            w.append(f"{PRESENT_COL[q.modality]}")
        if q.missing:
            w.append(f"NOT {PRESENT_COL[q.missing]}")
        if q.site:
            w.append(f"site_id IN ({','.join('?' * len(q.site))})")
            a += q.site
        if q.from_:
            w.append("recorded_at >= ?")
            a.append(q.from_)
        if q.to:
            w.append("recorded_at <= ?")
            a.append(q.to)
        if q.conf_min is not None:
            w.append("p >= ?")
            a.append(q.conf_min)
        if q.conflict is not None:
            w.append("conflict >= ?" if q.conflict else "conflict < ?")
            a.append(tau_conflict)
        if q.cluster:
            w.append("cluster_id = ?")
            a.append(q.cluster)
        if q.q:
            w.append("(species_text LIKE ? ESCAPE '\\' OR id LIKE ? ESCAPE '\\')")
            needle = "%" + q.q.lower().replace("%", "").replace("_", "\\_") + "%"
            a += [needle, needle]
        return (" WHERE " + " AND ".join(w)) if w else "", a

    def list_observations(self, q: ObsQuery, tau_conflict: float):
        where, args = self._where(q, tau_conflict)
        col = SORT_COL[q.sort]
        ck = (where, tuple(args))
        if ck not in self._count_cache:
            self._count_cache[ck] = self._cur().execute(f"SELECT COUNT(*) FROM observations{where}", args).fetchone()[0]
        total = self._count_cache[ck]
        page_where, page_args = where, list(args)
        if q.cursor:
            k, last = decode_cursor(q.cursor)
            cond = f"({col} < ? OR ({col} = ? AND id < ?))"
            page_where = (where + " AND " + cond) if where else " WHERE " + cond
            page_args += [k, k, last]
        rows = (
            self._cur()
            .execute(
                f"SELECT summary_json, {col} AS k FROM observations{page_where} ORDER BY {col} DESC, id DESC LIMIT ?",
                [*page_args, q.limit + 1],
            )
            .fetchall()
        )
        items = [json.loads(r[0]) for r in rows[: q.limit]]
        nxt = encode_cursor(rows[q.limit - 1][1], items[-1]["id"]) if len(rows) > q.limit else None
        return items, nxt, total

    def get_observation(self, obs_id: str):
        r = self._cur().execute("SELECT obs_json FROM observations WHERE id = ?", [obs_id]).fetchone()
        return json.loads(r[0]) if r else None

    def exists(self, obs_id: str) -> bool:
        return self._cur().execute("SELECT 1 FROM observations WHERE id = ?", [obs_id]).fetchone() is not None

    def summaries_for(self, ids):
        if not ids:
            return []
        rows = (
            self._cur()
            .execute(f"SELECT id, summary_json FROM observations WHERE id IN ({','.join('?' * len(ids))})", list(ids))
            .fetchall()
        )
        by = {i: json.loads(s) for i, s in rows}
        return [by[i] for i in ids if i in by]

    def overview_static(self):
        by = {m: {b: 0 for b in ("known", "unfamiliar", "ambiguous", "noise")} for m in ("audio", "image", "tabular")}
        for m, col in PRESENT_COL.items():
            for bucket, n in (
                self._cur().execute(f"SELECT bucket, COUNT(*) FROM observations WHERE {col} GROUP BY bucket").fetchall()
            ):
                by[m][bucket] = n
        n = self._cur().execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        src = (self._health or {}).get("sources", [])
        good = sum(1 for s in src if s["status"] == "good")
        return {"processed": n, "by_bucket": by, "data_health_score": round(100 * good / len(src), 1) if src else 0.0}

    def trends(self, site=None, from_=None, to=None):
        if not (site or from_ or to):
            return self._trends
        w, a = [], []
        if site:
            w.append("site_id = ?")
            a.append(site)
        if from_:
            w.append("recorded_at >= ?")
            a.append(from_)
        if to:
            w.append("recorded_at <= ?")
            a.append(to)
        rows = (
            self._cur()
            .execute(f"SELECT id, obs_json, summary_json FROM observations WHERE {' AND '.join(w)}", a)
            .fetchall()
        )
        obs = {i: json.loads(o) for i, o, _ in rows}
        summ = {i: json.loads(s) for i, _, s in rows}
        return build_trends(obs, summ, {})

    # ---------------------------------------------------------- in-memory tables
    def list_clusters(self):
        return sorted(self._clusters.values(), key=lambda c: -c["priority"]["score"])

    def get_cluster(self, cid):
        return self._clusters.get(cid)

    def map_points(self):
        return self._map

    def list_soundscapes(self):
        return list(self._soundscapes.values())

    def get_soundscape(self, sid):
        return self._soundscapes.get(sid)

    def inbox_base(self):
        return self._inbox

    def data_health(self):
        return self._health

    def pulse(self, site: str | None = None):
        return [p for p in self._pulse if site is None or p["site_id"] == site]

    def candidates(self):
        return self._candidates

    def licences(self, obs_ids):
        return {i: self._licences.get(i, []) for i in obs_ids}

    def metrics(self):
        return self._metrics

    def sites(self):
        return self._sites

    def species(self):
        return self._species

    def species_raw(self):
        return self._species_raw

    def nearby_records(self):
        return self._nearby
