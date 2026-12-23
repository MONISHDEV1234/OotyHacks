"""In-memory store over assembled contract dicts (fixtures mode; also used in tests)."""

from __future__ import annotations

import hashlib
import json

from api.store.base import ObsQuery, decode_cursor, encode_cursor, sort_value
from ooty_data.gold.assemble import trends as build_trends


class MemoryStore:
    def __init__(self, data: dict, kind: str = "fixtures", version: str | None = None):
        self.kind = kind
        self.d = data
        self._version = (
            version
            or hashlib.sha1(
                json.dumps(sorted(data["observations"]), separators=(",", ":")).encode(), usedforsecurity=False
            ).hexdigest()[:12]
        )
        self._species_text = {s["key"]: f"{s['key']} {s['common']} {s['scientific']}".lower() for s in data["species"]}

    def version(self) -> str:
        return self._version

    # ---------------------------------------------------------- observations
    def _match(self, s: dict, q: ObsQuery, tau_conflict: float) -> bool:
        if q.bucket and s["bucket"] not in q.bucket:
            return False
        if q.modality and not s["modalities"].get(q.modality, {}).get("present"):
            return False
        if q.missing and s["modalities"].get(q.missing, {}).get("present"):
            return False
        if q.site and s["site_id"] not in q.site:
            return False
        if q.from_ and s["recorded_at"] < q.from_:
            return False
        if q.to and s["recorded_at"] > q.to:
            return False
        if q.conf_min is not None and (s.get("p") is None or s["p"] < q.conf_min):
            return False
        if q.conflict is not None and (s["conflict"] >= tau_conflict) != q.conflict:
            return False
        if q.cluster and self.d["observations"][s["id"]].get("cluster_id") != q.cluster:
            return False
        if q.q:
            needle = q.q.lower()
            obs = self.d["observations"][s["id"]]
            keys = [t["species"]["key"] for t in obs["fusion"]["top"]]
            if not any(needle in self._species_text.get(k, "") for k in keys) and needle not in s["id"]:
                return False
        return True

    def list_observations(self, q: ObsQuery, tau_conflict: float):
        rows = [s for s in self.d["summaries"].values() if self._match(s, q, tau_conflict)]
        rows.sort(key=lambda s: (sort_value(s, q.sort), s["id"]), reverse=True)
        total = len(rows)
        if q.cursor:
            k, last = decode_cursor(q.cursor)
            rows = [s for s in rows if (sort_value(s, q.sort), s["id"]) < (k, last)]
        page = rows[: q.limit]
        nxt = encode_cursor(sort_value(page[-1], q.sort), page[-1]["id"]) if len(rows) > q.limit else None
        return page, nxt, total

    def get_observation(self, obs_id: str):
        return self.d["observations"].get(obs_id)

    def exists(self, obs_id: str) -> bool:
        return obs_id in self.d["observations"]

    def summaries_for(self, ids):
        return [self.d["summaries"][i] for i in ids if i in self.d["summaries"]]

    # ---------------------------------------------------------- the rest
    def list_clusters(self):
        return sorted(self.d["clusters"].values(), key=lambda c: -c["priority"]["score"])

    def get_cluster(self, cid):
        return self.d["clusters"].get(cid)

    def map_points(self):
        return self.d["map"]

    def list_soundscapes(self):
        return list(self.d["soundscapes"].values())

    def get_soundscape(self, sid):
        return self.d["soundscapes"].get(sid)

    def inbox_base(self):
        return self.d["inbox"]

    def trends(self, site=None, from_=None, to=None):
        if not (site or from_ or to):
            return self.d["trends"]
        obs = {
            k: o
            for k, o in self.d["observations"].items()
            if (not site or o["site_id"] == site)
            and (not from_ or o["recorded_at"] >= from_)
            and (not to or o["recorded_at"] <= to)
        }
        return build_trends(obs, self.d["summaries"], {})

    def data_health(self):
        return self.d["data_health"]

    def pulse(self, site: str | None = None):
        return [p for p in self.d.get("pulse", []) if site is None or p["site_id"] == site]

    def candidates(self):
        return self.d.get("candidates", [])

    def licences(self, obs_ids):
        lic = self.d.get("licences", {})
        return {i: lic.get(i, []) for i in obs_ids}

    def metrics(self):
        return self.d["metrics"]

    def sites(self):
        return self.d["sites"]

    def species(self):
        return self.d["species"]

    def species_raw(self) -> list[dict]:
        """Registry rows (elevation range, months, family) used for live assembly."""
        return self.d["_species_raw"]

    def nearby_records(self) -> dict:
        return self.d.get("_nearby", {})

    def overview_static(self):
        by = {m: {b: 0 for b in ("known", "unfamiliar", "ambiguous", "noise")} for m in ("audio", "image", "tabular")}
        for s in self.d["summaries"].values():
            for m, v in s["modalities"].items():
                if v["present"]:
                    by[m][s["bucket"]] += 1
        good = (
            [x for x in self.d["data_health"]["sources"] if x["status"] == "good"] if self.d.get("data_health") else []
        )
        n_src = len(self.d["data_health"]["sources"]) if self.d.get("data_health") else 0
        return {
            "processed": len(self.d["summaries"]),
            "by_bucket": by,
            "data_health_score": round(100 * len(good) / n_src, 1) if n_src else 0.0,
        }


def build_fixture_store(seed: int, n_obs: int, media_dir, render: bool) -> MemoryStore:
    from ooty_data.gold.assemble import assemble
    from ooty_models_stub.bundle import world_bundle
    from ooty_models_stub.world import generate

    w = generate(seed, n_obs)
    bundle = world_bundle(w, media_dir, render=render)
    data = assemble(bundle)
    data["_world"] = w
    data["_species_raw"] = w.species
    data["_nearby"] = bundle.nearby_records
    return MemoryStore(data, kind="fixtures", version=f"fixtures-{seed}-{n_obs}")
