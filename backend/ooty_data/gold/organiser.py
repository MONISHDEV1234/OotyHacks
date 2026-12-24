"""Organiser data intake (backend/backendDocs/02 § 3, docs/dataExtraction/sources/O1). Stages:

copy → inventory → profile → map → split. Raw files are copied read-only and never changed. `map` turns
their files into bronze manifest rows (data/manifests/organiser.parquet) so the normal silver steps run on
them. Each stage records its status in data/review/intake_stages.json, which the dashboard shows.
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
import shutil
import stat
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from ooty_data.io import read_json, read_parquet, sha256_file, write_json, write_parquet
from ooty_data.silver.validate import media_id_for, sniff_modality

IST = timezone(timedelta(hours=5, minutes=30))
STAGES = ("copy", "inventory", "profile", "map", "split")
TABLE_EXT = (".csv", ".tsv")


def now() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


class Intake:
    def __init__(self, data: Path):
        self.data = data
        self.review = data / "review"
        self.status_path = self.review / "intake_stages.json"
        self.current_path = self.review / "organiser_current.txt"

    # ------------------------------------------------------------ status
    def _status(self) -> dict:
        return read_json(self.status_path) if self.status_path.exists() else {"status": "waiting", "stages": []}

    def _set(self, stage: str, status: str, seconds: float | None = None, detail: str | None = None) -> None:
        st = self._status()
        st["stages"] = [s for s in st["stages"] if s["stage"] != stage] + [
            {
                "stage": stage,
                "status": status,
                **({"seconds": round(seconds, 1)} if seconds is not None else {}),
                **({"detail": detail} if detail else {}),
            }
        ]
        st["stages"].sort(key=lambda s: STAGES.index(s["stage"]) if s["stage"] in STAGES else 99)
        if status == "running":
            st.update(status="running", stage=stage, started_at=st.get("started_at") or now())
        elif status == "failed":
            st.update(status="failed", stage=stage)
        elif stage == STAGES[-1] and status == "done":
            st.update(status="done", stage=stage)
        write_json(self.status_path, st)

    def _run(self, stage: str, fn, *a, **kw):
        self._set(stage, "running")
        t = time.perf_counter()
        try:
            out = fn(*a, **kw)
        except Exception as e:
            self._set(stage, "failed", time.perf_counter() - t, str(e)[:200])
            raise
        self._set(stage, "done", time.perf_counter() - t)
        return out

    @property
    def root(self) -> Path:
        if not self.current_path.exists():
            raise FileNotFoundError("no organiser copy yet: run --stage copy first")
        return Path(self.current_path.read_text().strip())

    # ------------------------------------------------------------ stages
    def copy(self, src: Path) -> dict:
        return self._run("copy", self._copy, src)

    def _copy(self, src: Path) -> dict:
        src = src.resolve()
        if not src.is_dir():
            raise NotADirectoryError(src)
        dest = self.data / "bronze" / "organiser" / datetime.now(IST).strftime("%Y%m%d-%H%M")
        if dest.exists():
            raise FileExistsError(f"{dest} exists: wait a minute or remove it by hand")
        shutil.copytree(src, dest, symlinks=False)
        files = []
        for p in sorted(dest.rglob("*")):
            if p.is_file():
                files.append(
                    {"path": p.relative_to(dest).as_posix(), "bytes": p.stat().st_size, "sha256": sha256_file(p)}
                )
                p.chmod(stat.S_IRUSR | stat.S_IRGRP)  # read-only: bronze never changes
        write_json(dest.parent / f"{dest.name}.files.json", files)
        self.review.mkdir(parents=True, exist_ok=True)
        self.current_path.write_text(str(dest))
        return {"dest": str(dest), "files": len(files), "bytes": sum(f["bytes"] for f in files)}

    def verify_unchanged(self) -> bool:
        listing = read_json(self.root.parent / f"{self.root.name}.files.json")
        return all(sha256_file(self.root / f["path"]) == f["sha256"] for f in listing)

    def inventory(self) -> dict:
        return self._run("inventory", self._inventory)

    def _inventory(self) -> dict:
        root = self.root
        by_dir: dict[str, Counter] = defaultdict(Counter)
        sizes: Counter = Counter()
        for p in root.rglob("*"):
            if not p.is_file():
                continue
            top = p.relative_to(root).parts[0] if len(p.relative_to(root).parts) > 1 else "."
            kind = sniff_modality(p) or ("table" if p.suffix.lower() in TABLE_EXT else p.suffix.lower() or "other")
            by_dir[top][kind] += 1
            sizes[top] += p.stat().st_size
        inv = {d: {"files": dict(c), "bytes": sizes[d]} for d, c in sorted(by_dir.items())}
        write_json(self.review / "organiser_inventory.json", inv)
        lines = ["# Organiser data inventory", "", "| Folder | Files by type | Size (MB) |", "|---|---|---|"]
        lines += [
            f"| `{d}` | {', '.join(f'{k}: {v}' for k, v in x['files'].items())} | {x['bytes'] / 2**20:.1f} |"
            for d, x in inv.items()
        ]
        (self.review / "organiser_inventory.md").write_text("\n".join(lines) + "\n")
        return inv

    def profile(self, sample: int = 200) -> dict:
        return self._run("profile", self._profile, sample)

    def _profile(self, sample: int) -> dict:
        root = self.root
        out = {"tables": {}, "audio": {}, "images": {}}
        for p in sorted(root.rglob("*")):
            if p.is_file() and p.suffix.lower() in TABLE_EXT:
                out["tables"][p.relative_to(root).as_posix()] = profile_table(p)
        rng = random.Random(2026)
        auds = [p for p in root.rglob("*") if p.is_file() and sniff_modality(p) == "audio"]
        imgs = [p for p in root.rglob("*") if p.is_file() and sniff_modality(p) == "image"]
        if auds:
            import soundfile as sf

            srs, durs, bad = Counter(), [], 0
            for p in rng.sample(auds, min(sample, len(auds))):
                try:
                    i = sf.info(str(p))
                    srs[i.samplerate] += 1
                    durs.append(i.frames / i.samplerate)
                except Exception:  # noqa: BLE001
                    bad += 1
            out["audio"] = {
                "files": len(auds),
                "sampled": min(sample, len(auds)),
                "sample_rates": dict(srs),
                "duration_s": _stats(durs),
                "unreadable_in_sample": bad,
            }
        if imgs:
            from PIL import Image

            sizes, exif_time, bad = Counter(), 0, 0
            for p in rng.sample(imgs, min(sample, len(imgs))):
                try:
                    with Image.open(p) as im:
                        sizes[f"{im.size[0]}x{im.size[1]}"] += 1
                        exif_time += bool(im.getexif().get(36867) or im.getexif().get(306))
                except Exception:  # noqa: BLE001
                    bad += 1
            out["images"] = {
                "files": len(imgs),
                "sampled": min(sample, len(imgs)),
                "sizes": dict(sizes.most_common(5)),
                "with_exif_time": exif_time,
                "unreadable_in_sample": bad,
            }
        write_json(self.review / "organiser_profile.json", out)
        md = ["# Organiser data profile", ""]
        for name, t in out["tables"].items():
            md += [
                f"## `{name}`: {t['rows']} rows, {t['duplicate_rows']} duplicate rows",
                "",
                "| Column | Type | Missing % | Distinct | Looks like |",
                "|---|---|---|---|---|",
            ]
            md += [
                f"| `{c['name']}` | {c['type']} | {c['missing_pct']} | {c['distinct']} | {c['role'] or ''} |"
                for c in t["columns"]
            ]
            md += ["", f"Candidate keys: {', '.join(t['candidate_keys']) or 'none'}", ""]
        for k in ("audio", "images"):
            if out[k]:
                md += [f"## {k.title()}", "", "```", json.dumps(out[k], indent=2), "```", ""]
        (self.review / "organiser_profile.md").write_text("\n".join(md))
        return out

    def map(self, mapping: Path) -> dict:
        return self._run("map", self._map, mapping)

    def _map(self, mapping: Path) -> dict:
        cfg = yaml.safe_load(Path(mapping).read_text()) or {}
        root = self.root
        rel_base = self.data.parent
        tables = {}
        lookups: dict[str, dict[str, dict]] = {}

        def lookup(spec: str, key: str, path: Path):
            # "csv:<file>:<keycol>-><valcol>"  key is the file name (or stem) of the media file
            _, fname, cols = spec.split(":", 2)
            kc, vc = cols.split("->")
            if fname not in lookups:
                lookups[fname] = {r[kc]: r for r in read_table(root / fname)}
            row = lookups[fname].get(key) or lookups[fname].get(path.name) or lookups[fname].get(path.stem)
            return row.get(vc) if row else None

        def resolve(spec: str | None, p: Path, exif: dict):
            if not spec:
                return None
            if spec.startswith("path_part["):
                i = int(spec[len("path_part[") : -1])
                parts = p.relative_to(root).parts
                return parts[i] if -len(parts) <= i < len(parts) else None
            if spec.startswith("csv:"):
                return lookup(spec, p.relative_to(root).as_posix(), p)
            if spec.startswith("exif:"):
                return exif.get(spec[5:])
            if spec.startswith("const:"):
                return spec[6:]
            raise ValueError(f"unknown mapping spec {spec!r}")

        rows, unmatched = [], 0
        for group, role in (("audio", "organiser"), ("noise_audio", "noise"), ("images", "organiser")):
            for rule in cfg.get(group) or []:
                for p in sorted(root.glob(rule["glob"])):
                    if not p.is_file():
                        continue
                    modality = sniff_modality(p)
                    if modality is None:
                        unmatched += 1
                        continue
                    exif = _exif(p) if modality == "image" else {}
                    label = resolve(rule.get("label_from"), p, exif)
                    ts = resolve(rule.get("time_from"), p, exif)
                    if ts and len(str(ts)) == 19 and str(ts)[4] == ":":  # EXIF "YYYY:MM:DD HH:MM:SS"
                        ts = str(ts).replace(":", "-", 2).replace(" ", "T")
                    item = p.relative_to(root).as_posix()
                    rows.append(
                        {
                            "source": "organiser",
                            "item_id": item,
                            "role": rule.get("role", role),
                            "split": "none",
                            "species_raw": None if role == "noise" else label,
                            "species_key": None,
                            "scientific_name": None,
                            "gbif_key": None,
                            "url": f"organiser://{item}",
                            "local_path": (
                                p.relative_to(rel_base).as_posix() if rel_base in p.parents else p.as_posix()
                            ),
                            "bytes": p.stat().st_size,
                            "sha256": sha256_file(p),
                            "content_type": "audio/x-organiser" if modality == "audio" else "image/x-organiser",
                            "licence": cfg.get("licence", "organiser terms (team only)"),
                            "attribution": cfg.get("attribution", "Ooty Hacks 2026 organisers"),
                            "recorded_at": ts,
                            "lat": _f(resolve(rule.get("lat_from"), p, exif)),
                            "lon": _f(resolve(rule.get("lon_from"), p, exif)),
                            "elevation_m": None,
                            "location_id": resolve(rule.get("site_from"), p, exif),
                            "device_id": resolve(rule.get("device_from"), p, exif),
                            "group_id": resolve(rule.get("site_from"), p, exif),
                            "duration_s": None,
                            "sample_rate": None,
                            "width": None,
                            "height": None,
                            "retrieved_at": now(),
                            "status": "ok",
                            "error": None,
                            "extractor_version": "organiser-intake",
                        }
                    )
        write_parquet(self.data / "manifests" / "organiser.parquet", rows)
        for name, t in (cfg.get("tables") or {}).items():
            data = read_table(root / t["file"])
            if name == "species_reference":
                ref = [
                    {
                        "scientific": r.get(t.get("scientific", "scientific_name")),
                        "common": r.get(t.get("common", "common_name")),
                    }
                    for r in data
                ]
                write_parquet(self.data / "silver" / "organiser_reference.parquet", ref)
            else:
                out_rows = [dict(r) for r in data]
                if t.get("key") and t.get("join_to"):
                    # key ↔ file stem (or file name / relative path) of the mapped files of that group → media_id
                    mod = "image" if t["join_to"] == "images" else "audio"
                    by: dict[str, str] = {}
                    for m in rows:
                        if m["content_type"].startswith(mod):
                            mid = media_id_for("organiser", m["item_id"], mod)
                            for k in (Path(m["item_id"]).stem, Path(m["item_id"]).name, m["item_id"]):
                                by.setdefault(k, mid)
                    for r in out_rows:
                        r["media_id"] = by.get(str(r.get(t["key"], "")))
                    tables[f"{name}_joined"] = sum(r["media_id"] is not None for r in out_rows)
                write_parquet(self.data / "silver" / f"organiser_{name}.parquet", out_rows)
            tables[name] = len(data)
        return {"manifest_rows": len(rows), "unmatched_files": unmatched, "tables": tables}

    def split(
        self,
        mode: str = "zero_shot",
        frac: float = 0.25,
        group: str = "location_id",
        sealed: list[str] | None = None,
        seed: int = 2026,
    ) -> dict:
        return self._run("split", self._split, mode, frac, group, sealed or [], seed)

    def _split(self, mode: str, frac: float, group: str, sealed: list[str], seed: int) -> dict:
        path = self.data / "manifests" / "organiser.parquet"
        rows = read_parquet(path)
        sealed_n = {s.strip().lower() for s in sealed}
        if mode == "zero_shot":
            for r in rows:
                r["split"] = "organiser_test"
        elif mode == "adapt":
            groups = sorted({r.get(group) or "_none" for r in rows if r["role"] == "organiser"})
            rng = random.Random(seed)
            k = max(1, round(len(groups) * frac)) if len(groups) > 1 else 0
            adapt = set(rng.sample(groups, k))
            for r in rows:
                g = r.get(group) or "_none"
                is_sealed = (r.get("species_raw") or "").strip().lower() in sealed_n
                r["split"] = "organiser_adapt" if g in adapt and not is_sealed else "organiser_test"
                if r["role"] == "noise":
                    r["split"] = "organiser_adapt" if g in adapt else "organiser_test"
        else:
            raise ValueError("mode must be zero_shot or adapt")
        write_parquet(path, rows)
        by = Counter(r["split"] for r in rows)
        groups_in = defaultdict(set)
        for r in rows:
            groups_in[r.get(group) or "_none"].add(r["split"])
        leaks = [
            g
            for g, s in groups_in.items()
            if len(s) > 1
            and mode == "adapt"
            and not all(
                (r.get("species_raw") or "").strip().lower() in sealed_n
                for r in rows
                if (r.get(group) or "_none") == g and r["split"] == "organiser_test"
            )
        ]
        digest = hashlib.sha256(json.dumps(sorted((r["item_id"], r["split"]) for r in rows)).encode()).hexdigest()[:16]
        write_json(
            self.review / "organiser_split.json",
            {"mode": mode, "group": group, "counts": dict(by), "hash": digest, "groups_in_both": leaks},
        )
        return {"mode": mode, "counts": dict(by), "hash": digest, "groups_in_both": len(leaks)}


# ---------------------------------------------------------------- helpers
def read_table(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        sample = f.read(4096)
        f.seek(0)
        delim = "\t" if path.suffix.lower() == ".tsv" or sample.count("\t") > sample.count(",") else ","
        return list(csv.DictReader(f, delimiter=delim))


ROLE_HINTS = {
    "species": ("species", "scientific", "taxon", "label", "class"),
    "time": ("time", "date"),
    "lat": ("lat",),
    "lon": ("lon", "lng"),
    "site": ("site", "location", "station", "camera", "recorder"),
    "elevation": ("elev", "altitude", "alt"),
}


def profile_table(path: Path) -> dict:
    rows = read_table(path)
    cols = list(rows[0].keys()) if rows else []
    out_cols = []
    for c in cols:
        vals = [r.get(c) for r in rows]
        present = [v for v in vals if v not in (None, "", "NA", "NaN", "null")]
        typ = "number" if present and all(_f(v) is not None for v in present[:200]) else "text"
        role = next((k for k, hints in ROLE_HINTS.items() if any(h in c.lower() for h in hints)), None)
        out_cols.append(
            {
                "name": c,
                "type": typ,
                "missing_pct": round(100 * (1 - len(present) / max(1, len(vals))), 1),
                "distinct": len(set(present)),
                "role": role,
            }
        )
    keys = [c["name"] for c in out_cols if c["distinct"] == len(rows) and c["missing_pct"] == 0 and rows]
    dup = len(rows) - len({tuple(r.values()) for r in rows})
    return {"rows": len(rows), "columns": out_cols, "candidate_keys": keys, "duplicate_rows": dup}


def _f(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _stats(xs: list[float]) -> dict:
    if not xs:
        return {}
    xs = sorted(xs)
    return {"min": round(xs[0], 2), "median": round(xs[len(xs) // 2], 2), "max": round(xs[-1], 2)}


def _exif(p: Path) -> dict:
    from PIL import ExifTags, Image

    try:
        with Image.open(p) as im:
            ex = im.getexif()
            d = {ExifTags.TAGS.get(k, str(k)): v for k, v in ex.items()}
            d.update({ExifTags.TAGS.get(k, str(k)): v for k, v in ex.get_ifd(0x8769).items()})
            return {k: str(v) for k, v in d.items()}
    except Exception:  # noqa: BLE001
        return {}
