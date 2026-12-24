"""python -m api.export_snapshot: static copy of every GET + the media it uses (backend/backendDocs/07 § 2).

File names: the API path without "/api/", query keys sorted, encoded as "__k=v":
  /api/observations?sort=priority&bucket=unfamiliar → <out>/observations__bucket=unfamiliar__sort=priority.json
  /api/observations/obs_000123                      → <out>/observations/obs_000123.json
Media URLs "/media/…" are rewritten to "/snapshot/media/…" and the files copied to <out>/media/…, so the
built SPA (api.ts reading /snapshot/… instead of /api/…) runs from any static server with no Python."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import yaml

IST = timezone(timedelta(hours=5, minutes=30))
MAX_BYTES = 2 * 1024**3
# Exported when they have results; a 404 (not run yet) is recorded in the manifest as absent, not an error.
OPTIONAL = ("ghost",)
PAGES_PER_PRESET = 3
PRESETS = [
    {},
    {"sort": "priority"},
    *({"bucket": b} for b in ("known", "unfamiliar", "ambiguous", "noise")),
    *({"modality": m} for m in ("audio", "image")),
    {"conflict": "true"},
]
MEDIA_PREFIX = "/media/"
SNAP_MEDIA_PREFIX = "/snapshot/media/"


class SnapshotError(RuntimeError):
    pass


def file_name(url: str) -> str:
    u = urlsplit(url)
    path = u.path.removeprefix("/api/").strip("/")
    q = sorted(parse_qsl(u.query, keep_blank_values=True))
    for k, v in q:
        if "/" in v or "__" in v or "/" in k:
            raise SnapshotError(f"query value cannot be encoded in a file name: {k}={v}")
    return path + "".join(f"__{k}={v}" for k, v in q)


def media_refs(obj, out: set) -> None:
    if isinstance(obj, str):
        if obj.startswith(MEDIA_PREFIX):
            out.add(obj[len(MEDIA_PREFIX) :])
    elif isinstance(obj, dict):
        for v in obj.values():
            media_refs(v, out)
    elif isinstance(obj, list):
        for v in obj:
            media_refs(v, out)


def rewrite_media(obj):
    if isinstance(obj, str):
        return SNAP_MEDIA_PREFIX + obj[len(MEDIA_PREFIX) :] if obj.startswith(MEDIA_PREFIX) else obj
    if isinstance(obj, dict):
        return {k: rewrite_media(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [rewrite_media(v) for v in obj]
    return obj


def load_demo(path: Path) -> dict:
    return (yaml.safe_load(path.read_text()) or {}) if path.exists() else {}


def export_snapshot(
    client, out: Path, media_dir: Path, demo: dict, media: str = "subset", max_obs: int = 2000, pdf: bool = False
) -> dict:
    """`client` is a TestClient (or anything with .get) on a started app. Returns the manifest."""
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    written: dict[str, int] = {}
    refs: set[str] = set()
    errors: list[str] = []
    absent: list[str] = []  # optional endpoints with no results yet: the page shows the same "not run yet" state

    def get(url: str, kind: str = "json", as_url: str | None = None, transform=None, optional: bool = False):
        r = client.get(url)
        if optional and r.status_code == 404:
            absent.append(url)
            return None
        if r.status_code != 200:
            errors.append(f"{url} → {r.status_code}")
            return None
        name = file_name(as_url or url) + (".json" if kind == "json" else f".{kind}")
        dest = out / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if kind == "json":
            body = r.json()
            if transform:
                body = transform(body)
            if url == "/api/health":
                body = {**body, "mode": "snapshot", "models_ready": False, "queue_length": 0, "gpu_worker": "stopped"}
            media_refs(body, refs)
            data = json.dumps(rewrite_media(body), separators=(",", ":"), ensure_ascii=False).encode()
        elif kind == "html":
            media_refs([s for s in _attr_urls(r.text)], refs)
            data = r.text.replace(f'"{MEDIA_PREFIX}', f'"{SNAP_MEDIA_PREFIX}').encode()
            body = None
        else:
            data, body = r.content, None
        dest.write_bytes(data)
        written[name] = len(data)
        return body

    health = get("/api/health")
    if health is None:
        raise SnapshotError("app did not answer /api/health")
    for url in (
        "overview",
        "trends",
        "data-health",
        "metrics",
        "map",
        "clusters",
        "inbox",
        "soundscapes",
        "pulse",
        "candidates",
        "discovery/probes",
    ):
        get(f"/api/{url}")
    for url in OPTIONAL:
        get(f"/api/{url}", optional=True)

    # Pages: real cursors are base64url (may contain "__"), so the snapshot uses tokens s2, s3 instead.
    # The UI sends next_cursor back verbatim, so it asks for exactly the file written here.
    obs_ids: list[str] = []

    def qs(q: dict) -> str:
        return ("?" + "&".join(f"{k}={v}" for k, v in sorted(q.items()))) if q else ""

    for preset in PRESETS:
        cursor = None
        for page_no in range(1, PAGES_PER_PRESET + 1):
            real = {**preset, **({"cursor": cursor} if cursor else {})}
            token = {**preset, **({"cursor": f"s{page_no}"} if page_no > 1 else {})}
            nxt: dict = {}

            def relink(body, page_no=page_no, nxt=nxt):
                nxt["real"] = body.get("next_cursor")
                last = page_no == PAGES_PER_PRESET or not body.get("next_cursor")
                return {**body, "next_cursor": None if last else f"s{page_no + 1}"}

            page = get("/api/observations" + qs(real), as_url="/api/observations" + qs(token), transform=relink)
            if not page:
                break
            obs_ids += [x["id"] for x in page["items"]]
            cursor = nxt.get("real")
            if not cursor:
                break

    clusters = client.get("/api/clusters").json()
    inbox = client.get("/api/inbox").json()
    heroes = list(demo.get("hero_observations") or [])
    top = client.get("/api/observations?sort=priority&limit=200").json()["items"]
    want = [*heroes, *(i["ref_id"] for i in inbox if i["kind"] == "observation")]
    for c in clusters:
        detail = get(f"/api/clusters/{c['id']}")
        if detail:
            want += [e["id"] for e in detail["exemplars"]]
    want += [x["id"] for x in top] + obs_ids
    seen: set[str] = set()
    for oid in want:
        if oid in seen or len(seen) >= max_obs:
            continue
        seen.add(oid)
        get(f"/api/observations/{oid}")
    for s in client.get("/api/soundscapes").json():
        get(f"/api/soundscapes/{s['id']}")
    for p in client.get("/api/discovery/probes").json():
        get(f"/api/discovery/probes/{p['probe_id']}")
    for oid in heroes:
        get(f"/api/dossier/observation/{oid}", "html")
        if pdf:
            get(f"/api/dossier/observation/{oid}?format=pdf", "pdf")
    for c in clusters:
        get(f"/api/dossier/cluster/{c['id']}", "html")

    missing = []
    media_bytes = 0
    if media == "all":
        shutil.copytree(media_dir, out / "media", dirs_exist_ok=True)
        media_bytes = sum(f.stat().st_size for f in (out / "media").rglob("*") if f.is_file())
        missing = [r for r in sorted(refs) if not (media_dir / r).is_file()]
    else:
        for rel in sorted(refs):
            src = (media_dir / rel).resolve()
            if media_dir.resolve() not in src.parents or not src.is_file():
                missing.append(rel)
                continue
            dest = out / "media" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            media_bytes += src.stat().st_size

    total = sum(written.values()) + media_bytes
    manifest = {
        "built_at": datetime.now(IST).isoformat(timespec="seconds"),
        "gold_version": health["gold_version"],
        "store": health["store"],
        "git_commit": _git_commit(),
        "files": len(written) + len(refs),
        "bytes": total,
        "endpoints": sorted(written),
        "media_files": len(refs),
        "missing": missing,
        "errors": errors,
        "absent": absent,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    if errors:
        raise SnapshotError(f"{len(errors)} request(s) failed, e.g. {errors[:3]}")
    if missing:
        raise SnapshotError(f"{len(missing)} referenced media file(s) missing, e.g. {missing[:3]}")
    if total > MAX_BYTES:
        raise SnapshotError(f"snapshot is {total / 2**30:.2f} GB (> 2 GB): use --media subset or lower --max-obs")
    return manifest


def _attr_urls(html: str) -> list[str]:
    import re

    return re.findall(r'(?:src|href)="(/media/[^"]+)"', html)


def _git_commit() -> str | None:
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5)
        return r.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m api.export_snapshot")
    ap.add_argument("--out", type=Path, default=None, help="default: paths.snapshot (frontend/web/public/snapshot)")
    ap.add_argument("--media", choices=["subset", "all"], default="subset")
    ap.add_argument("--max-obs", type=int, default=2000)
    ap.add_argument("--mode", choices=["gold", "fixtures"], default="gold")
    ap.add_argument("--demo", type=Path, default=Path("backend/config/demo.yaml"))
    ap.add_argument("--pdf", action="store_true", help="also pre-render hero dossier PDFs (needs Chromium)")
    a = ap.parse_args(argv)

    from fastapi.testclient import TestClient

    from api.main import create_app, media_dir
    from api.settings import load_settings

    s = load_settings(api_mode=a.mode, models="stub")
    out = a.out or s.path(s.paths.snapshot)
    t = time.perf_counter()
    with TestClient(create_app(s)) as c:
        try:
            m = export_snapshot(c, out, media_dir(s), load_demo(a.demo), a.media, a.max_obs, a.pdf)
        except SnapshotError as e:
            print(f"snapshot FAILED: {e}", file=sys.stderr)
            return 1
    print(
        f"snapshot ok: {m['files']} files, {m['bytes'] / 2**20:.1f} MB, gold {m['gold_version']}, "
        f"{time.perf_counter() - t:.1f} s → {out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
