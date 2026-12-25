"""Choose and download wildlife recordings: research-grade iNaturalist sounds, found through GBIF.

Recordists, not recordings, are split into train / val / test: one person's phone, place and habits repeat, and a
model that has heard them can look better than it is. A recordist who has a sealed species is a test recordist for
every species, so no sealed recording has to be thrown away and nobody is on both sides.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

OPEN = (
    "creativecommons.org/publicdomain/zero",
    "creativecommons.org/licenses/by/",
    "creativecommons.org/licenses/by-nc/",
)
GROUPS = ("known", "val_unknown", "test_unknown", "other")


def ask(url: str, agent: str, method: str = "GET", tries: int = 4):
    """Open a web address, waiting longer after each busy or failed answer."""
    for i in range(tries):
        try:
            return urllib.request.urlopen(  # noqa: S310
                urllib.request.Request(url, headers={"User-Agent": agent}, method=method),  # noqa: S310
                timeout=60,
            )
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or i == tries - 1:
                raise
        except OSError:
            if i == tries - 1:
                raise
        time.sleep(2**i)
    raise OSError("no attempt")


class Line(threading.local):
    """One open connection per worker, used for file after file: opening one takes longer than most files."""

    conn = None

    def get(self, url: str, agent: str, most: int) -> bytes:
        u = urllib.parse.urlparse(url)
        for _ in range(2):  # the server may have closed an idle connection: open a new one, once
            try:
                self.conn = self.conn or http.client.HTTPSConnection(u.hostname, timeout=60)
                self.conn.request("GET", f"{u.path}?{u.query}" if u.query else u.path, headers={"User-Agent": agent})
                r = self.conn.getresponse()
                body = r.read(most)
                if r.status == 200 and r.isclosed():
                    return body
            except (OSError, http.client.HTTPException):
                pass
            if self.conn:
                self.conn.close()
            self.conn = None
        with ask(url, agent) as r:  # moved, busy or missing: the patient way
            return r.read(most)


def usable(rec: dict, names: list[str] | None) -> dict | None:
    """One row for a GBIF record, or None when the name, licence, sound or recordist is missing."""
    label = str(rec.get("species") or rec.get("scientificName") or "").lower()
    said = f"{rec.get('scientificName', '')}|{rec.get('verbatimScientificName', '')}|{label}".lower().split("|")
    if names and not any(s.startswith(n) for s in said for n in names):
        return None
    sound = next((m for m in rec.get("media", []) if m.get("type") == "Sound" and m.get("identifier")), None)
    by = rec.get("recordedBy")
    if not sound or not by or not any(k in (sound.get("license") or "") for k in OPEN):
        return None
    url = sound["identifier"]
    end = url.split("?")[0].rsplit(".", 1)[-1].lower()
    if urllib.parse.urlparse(url).hostname != "static.inaturalist.org" or not end.isalnum():
        return None
    return {
        "id": str(rec["key"]),
        "recordist": by,
        "label": label,
        "date": str(rec.get("eventDate", ""))[:10],
        "country": rec.get("countryCode"),
        "lat": rec.get("decimalLatitude"),
        "lon": rec.get("decimalLongitude"),
        "url": url,
        "local": f"{rec['key']}.{end}",
        "licence": sound["license"],
        "credit": f"{sound.get('rightsHolder') or sound.get('creator') or by}, {rec.get('references', '')}",
    }


def search(key: int, names: list[str] | None, cfg: dict, **more) -> pd.DataFrame:
    c, rows = cfg["gbif"], []
    q = {"datasetKey": c["dataset"], "mediaType": "Sound", "taxonKey": key, "limit": 300, **more}
    for offset in range(0, c["most"], 300):
        with ask(f"{c['search']}?{urllib.parse.urlencode({**q, 'offset': offset})}", cfg["user_agent"]) as r:
            page = json.load(r)
        rows += [u for rec in page["results"] if (u := usable(rec, names))]
        if page["endOfRecords"]:
            break
        time.sleep(0.2)
    return pd.DataFrame(rows)


def split_recordists(rows: pd.DataFrame, share: dict, seed: int) -> dict[str, str]:
    """A fixed, repeatable side for every recordist. Sealed species decide first, then validation unknowns."""
    names, edges, out = list(share), np.cumsum(list(share.values())), {}
    for who in sorted(rows.recordist.unique()):
        u = int(hashlib.sha256(f"{seed}:{who}".encode()).hexdigest()[:12], 16) / 16**12
        out[who] = names[min(int(np.searchsorted(edges, u, side="right")), len(names) - 1)]
    for group, side in (("val_unknown", "val"), ("test_unknown", "test")):
        out.update(dict.fromkeys(rows[rows.group == group].recordist, side))
    return out


def pick(rows: pd.DataFrame, count: dict, cfg: dict, rng: np.random.Generator) -> pd.DataFrame:
    """Up to `count` recordings per side, few per recordist, spread over recordists. Newest first for the test."""
    out = []
    for side, n in count.items():
        r = rows[rows.split == side]
        r = r.iloc[rng.permutation(len(r))]
        if side == "test":
            r = r.sort_values("new", ascending=False, kind="stable")
        turn = r.groupby("recordist").cumcount()
        # a sealed species is too rare to waste: every recording may be used
        cap = n if rows.group.iloc[0] == "test_unknown" else cfg["per_recordist"][side]
        r = r.assign(turn=turn)[turn < cap].sort_values("turn", kind="stable")
        out.append(r.head(n).drop(columns="turn"))
    return pd.concat(out)


def choose(found: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """The list of recordings to get. An observation that carries several species' names is used once."""
    rng, b = np.random.default_rng(cfg["seed"]), cfg["birds"]
    found = found.sort_values(["group", "species", "id"]).drop_duplicates("id").reset_index(drop=True)
    side = split_recordists(found, cfg["split"], cfg["seed"])
    found = found.assign(split=found.recordist.map(side), new=found.date >= cfg["new_since"])
    out = []
    for (group, _), rows in found.groupby(["group", "species"], sort=True):
        if group == "birds":
            rows = rows.iloc[rng.permutation(len(rows))].groupby("label").head(b["per_species"])
        out.append(pick(rows, cfg["count"][group], cfg, rng))
    got = pd.concat(out, ignore_index=True)
    return got.assign(far=got.species.isin(cfg["far"]))


def size_of(url: str, agent: str) -> int:
    """Size in bytes, or 0 when the file is gone."""
    try:
        with ask(url, agent, "HEAD", 3) as r:
            return int(r.headers.get("content-length") or 0)
    except (OSError, ValueError):
        return 0


def plan(cfg: dict, root: Path) -> pd.DataFrame:
    """Search, choose and measure. Nothing is downloaded yet."""
    jobs = [(g, s, v[0], v[1:], {}) for g in GROUPS for s, v in cfg[g].items()]
    jobs += [(g, s, k, n, {"eventDate": f"{cfg['new_since']},2030-01-01"}) for g, s, k, n, _ in jobs]
    b = cfg["birds"]
    jobs.append(("birds", "bird", b["key"], None, {"country": b["country"]}))

    def find(job):
        group, species, key, names, more = job
        return search(key, names, cfg, **more).assign(group=group, species=species)

    with ThreadPoolExecutor(4) as ex:
        found = pd.concat(ex.map(find, jobs), ignore_index=True)
    with ThreadPoolExecutor(cfg["workers"]) as ex:
        got = choose(found, cfg)
        got["bytes"] = list(ex.map(lambda u: size_of(u, cfg["user_agent"]), got.url))
    got["skipped"] = np.where(got.bytes == 0, "gone", np.where(got.bytes > cfg["limits"]["file_mb"] * 1e6, "big", ""))
    work = root / cfg["work"]
    work.mkdir(parents=True, exist_ok=True)
    got.to_parquet(work / "plan.parquet")
    return got


def add(cfg: dict, root: Path) -> pd.DataFrame:
    """Put the species under `added` on an existing plan. Nothing chosen before moves: a recordist keeps their side,
    and one who also recorded a hidden species is kept out of training."""
    path = root / cfg["work"] / "plan.parquet"
    old, new = pd.read_parquet(path), []
    old = old[~old.species.isin(cfg["added"])]
    hidden = [
        search(v[0], v[1:], cfg).assign(group=g, species=s)
        for g in ("val_unknown", "test_unknown")
        for s, v in cfg[g].items()
    ]
    for s, countries in cfg["added"].items():
        key, *names = cfg["known"][s]
        new.append(search(key, names, cfg).assign(group="known", species=s))
        new[-1] = new[-1][new[-1].country.isin(countries)]
    found = pd.concat([*new, *hidden], ignore_index=True).drop_duplicates("id")
    side = split_recordists(found, cfg["split"], cfg["seed"]) | dict(zip(old.recordist, old.split, strict=True))
    found = found[found.group == "known"]
    found = found.assign(split=found.recordist.map(side), new=found.date >= cfg["new_since"], far=False)
    old = old[~old.id.isin(found.id)]  # it was there as "some other bird"
    rng = np.random.default_rng(cfg["seed"])
    got = pd.concat([pick(r, cfg["count"]["known"], cfg, rng) for _, r in found.groupby("species")], ignore_index=True)
    with ThreadPoolExecutor(cfg["workers"]) as ex:
        got["bytes"] = list(ex.map(lambda u: size_of(u, cfg["user_agent"]), got.url))
    got["skipped"] = np.where(got.bytes == 0, "gone", np.where(got.bytes > cfg["limits"]["file_mb"] * 1e6, "big", ""))
    out = pd.concat([old, got], ignore_index=True)
    out.to_parquet(path)
    return out


class Budget:
    """Counts bytes over all workers and refuses a file that would pass the limit."""

    def __init__(self, limit: float):
        self.left, self.lock = int(limit), threading.Lock()

    def take(self, n: int) -> bool:
        with self.lock:
            ok = n <= self.left
            self.left -= n if ok else 0
            return ok


def get_one(row, folder: Path, cfg: dict, budget: Budget, line: Line) -> tuple[str | None, int, str | None]:
    """(sha256, bytes, error) for one recording; written to a .part file first, so a stop leaves no half file."""
    dest = folder / row.local
    if not dest.exists():
        if not budget.take(int(row.bytes)):
            return None, 0, "size limit reached"
        part, most = dest.with_name(dest.name + ".part"), int(cfg["limits"]["file_mb"] * 1e6) + 1
        try:
            body = line.get(row.url, cfg["user_agent"], most)
            if len(body) in (0, most):
                return None, 0, "empty or bigger than announced"
            part.write_bytes(body)
            os.replace(part, dest)
        except OSError as e:
            return None, 0, f"HTTP {e.code}" if isinstance(e, urllib.error.HTTPError) else type(e).__name__
    body = dest.read_bytes()
    return hashlib.sha256(body).hexdigest(), len(body), None


def download(cfg: dict, root: Path, limit: int | None = None) -> pd.DataFrame:
    """Get everything on the plan. Safe to run again: files already here are only checked."""
    p = pd.read_parquet(root / cfg["work"] / "plan.parquet")
    p = p[p.skipped == ""].reset_index(drop=True)
    p = p.head(limit) if limit else p
    folder = root / cfg["data"]
    folder.mkdir(parents=True, exist_ok=True)
    here = sum(f.stat().st_size for f in folder.iterdir())
    budget = Budget(cfg["limits"]["total_gb"] * 1e9 - here)
    line = Line()
    with ThreadPoolExecutor(cfg["workers"]) as ex:
        res = list(ex.map(lambda r: get_one(r, folder, cfg, budget, line), p.itertuples()))
    p["sha256"], p["bytes"], p["error"] = zip(*res, strict=True)
    p["source"] = "iNaturalist, via GBIF"
    # the same sound uploaded twice counts once; a sealed copy wins, then validation, so nothing leaks into training
    order = p.split.map({"test": 0, "val": 1, "train": 2})
    first = p.assign(order=order).sort_values(["order", "id"]).drop_duplicates("sha256").index
    p["copy"] = ~p.index.isin(first) & p.error.isna()
    p.drop(columns="skipped").to_parquet(root / cfg["work"] / "manifest.parquet")
    return p
