"""Silver step 1: validate and normalise bronze manifests → media.parquet + quarantine.parquet
(backend/backendDocs/02 § 2.1). Every manifest row ends up in exactly one of the two tables."""

from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ooty_data.io import read_parquet, sha256_file

IST = timezone(timedelta(hours=5, minutes=30))
MEDIA_TYPES = ("audio/", "image/")


def sniff_modality(path: Path) -> str | None:
    try:
        head = path.open("rb").read(16)
    except OSError:
        return None
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE" or head[:4] in (b"OggS", b"fLaC") or head[:3] == b"ID3":
        return "audio"
    if len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0 and head[:3] != b"\xff\xd8\xff":
        return "audio"
    if head[4:11] in (b"ftypM4A", b"ftypmp4", b"ftypiso", b"ftypdas"):  # phone recordings
        return "audio"
    if head[:3] == b"\xff\xd8\xff" or head[:8] == b"\x89PNG\r\n\x1a\n":
        return "image"
    return None


def to_ist(ts) -> str | None:
    if ts in (None, ""):
        return None
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=IST)  # naive times are local field times
    return d.astimezone(IST).isoformat(timespec="seconds")


def media_id_for(source: str, item_id: str, modality: str) -> str:
    h = int(hashlib.sha1(f"{source}|{item_id}".encode(), usedforsecurity=False).hexdigest(), 16) % 10**10
    return f"{'aud' if modality == 'audio' else 'img'}_{h:010d}"


def _decode(path: Path, modality: str) -> dict:
    if modality == "audio":
        import soundfile as sf

        try:
            info = sf.info(str(path))
            return {
                "duration_s": info.frames / float(info.samplerate),
                "sample_rate": info.samplerate,
                "channels": info.channels,
            }
        except Exception:  # noqa: BLE001  (mp3 etc.)
            import subprocess

            out = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration:stream=sample_rate,channels",
                    "-of",
                    "default=nw=1",
                    str(path),
                ],
                capture_output=True,
                text=True,
                timeout=20,
            )
            kv = dict(line.split("=", 1) for line in out.stdout.splitlines() if "=" in line)
            if out.returncode or "duration" not in kv:
                raise ValueError("audio not decodable") from None
            return {
                "duration_s": float(kv["duration"]),
                "sample_rate": int(float(kv.get("sample_rate", 0)) or 0),
                "channels": int(kv.get("channels", 1)),
            }
    from PIL import Image

    with Image.open(path) as im:
        im.verify()
    with Image.open(path) as im:
        im.load()
        grey = im.mode in ("L", "LA", "I", "F")
        return {"width": im.size[0], "height": im.size[1], "is_greyscale": grey}


def validate(base: Path, manifests: list[dict], verify_hash: bool = True, workers: int = 4):
    """Returns (media_rows, quarantine_rows). `base` is the repo root that local_path is relative to."""
    now = datetime.now(IST).isoformat(timespec="seconds")

    def one(m: dict):
        key = f"{m.get('source')}:{m.get('item_id')}"

        def q(rule, value=None, detail=""):
            return None, {
                "table": "media",
                "row_key": key,
                "rule": rule,
                "value": None if value is None else str(value),
                "detail": detail,
                "at": now,
            }

        if m.get("status") not in ("ok", "skipped"):
            return q("download_failed", m.get("status"), m.get("error") or "")
        path = Path(m["local_path"])
        path = path if path.is_absolute() else base / path
        if not path.exists():
            return q("file_missing", m["local_path"])
        if verify_hash and m.get("sha256") and sha256_file(path) != m["sha256"]:
            return q("sha256_mismatch", m["sha256"])
        modality = sniff_modality(path)
        if modality is None:
            return q("unknown_content", m.get("content_type"))
        try:
            dec = _decode(path, modality)
        except Exception as e:  # noqa: BLE001
            return q(f"{modality}_not_decodable", detail=str(e)[:200])
        if modality == "audio" and not dec.get("duration_s"):
            return q("audio_zero_duration")
        if not m.get("licence") or not m.get("attribution"):
            return q("licence_or_attribution_missing")
        recorded = to_ist(m.get("recorded_at"))
        missing = [
            f
            for f, v in (
                ("recorded_at", recorded),
                ("lat", m.get("lat")),
                ("lon", m.get("lon")),
                ("site_id", m.get("location_id")),
                ("label", m.get("species_raw") or m.get("species_key")),
            )
            if v in (None, "")
        ]
        lat, lon = m.get("lat"), m.get("lon")
        if lat is not None and not -90 <= float(lat) <= 90 or lon is not None and not -180 <= float(lon) <= 180:
            return q("coordinates_out_of_range", f"{lat},{lon}")
        row = {
            "media_id": media_id_for(m["source"], str(m["item_id"]), modality),
            "source": m["source"],
            "item_id": str(m["item_id"]),
            "modality": modality,
            "path": m["local_path"],
            "sha256": m.get("sha256") or sha256_file(path),
            "bytes": path.stat().st_size,
            "duration_s": dec.get("duration_s"),
            "sample_rate": dec.get("sample_rate"),
            "channels": dec.get("channels"),
            "width": dec.get("width"),
            "height": dec.get("height"),
            "is_greyscale": dec.get("is_greyscale"),
            "recorded_at": recorded,
            "site_id": m.get("location_id"),
            "device_id": m.get("device_id"),
            "lat": float(lat) if lat is not None else None,
            "lon": float(lon) if lon is not None else None,
            "coord_uncertainty_m": m.get("coord_uncertainty_m"),
            "label_raw": (m.get("species_raw") or "").strip() or None,
            "scientific_name": m.get("scientific_name") or None,
            "gbif_key": int(m["gbif_key"]) if m.get("gbif_key") not in (None, "") else None,
            "species_key": m.get("species_key") or None,
            "label_level": "species" if m.get("species_key") else "none",
            "role": m.get("role"),
            "split": m.get("split"),
            "group_id": m.get("group_id"),
            "licence": m["licence"],
            "attribution": m["attribution"],
            "dup_of": None,
            "missing_fields": missing,
            "quarantined": False,
        }
        return row, None

    rows = [m for m in manifests if str(m.get("content_type", "")).startswith(MEDIA_TYPES)]
    with ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(one, rows))
    media = [r for r, _ in res if r]
    quarantine = [q for _, q in res if q]
    return media, quarantine


def load_manifests(manifest_dir: Path) -> list[dict]:
    out = []
    for f in sorted(manifest_dir.glob("*.parquet")):
        out += read_parquet(f)
    return out
