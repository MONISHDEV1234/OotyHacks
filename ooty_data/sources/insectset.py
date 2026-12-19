"""D11 — InsectSet459 metadata and subset audio extractor."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ooty_data.core.config import Config, sanitize_ntfs_component
from ooty_data.core.log import JsonlLogger
from ooty_data.core.manifest import Manifest, read_plan
from ooty_data.core.runrecord import extractor_version
from ooty_data.core.verify import sha256_file, verify_audio
from ooty_data.sources._common import base_manifest_row, normalize_licence, trim_to_flac
from ooty_data.sources.base import Item, RunOptions, RunResult


def fetch_metadata(cfg: Config) -> list[Path]:
    from huggingface_hub import snapshot_download

    repo = cfg.sources.get("insectset", {}).get("hf_repo", "academic-datasets/InsectSet459")
    meta_dir = cfg.bronze_dir / "insectset" / "meta"
    meta_dir.mkdir(parents=True, exist_ok=True)
    token = cfg.env("HF_TOKEN") or None
    snapshot_download(
        repo_id=repo,
        repo_type="dataset",
        local_dir=str(meta_dir),
        allow_patterns=["*.csv", "README*"],
        token=token,
    )
    return sorted(meta_dir.glob("*.csv"))


def plan(cfg: Config, manifest: Manifest) -> list[Item]:
    plan_df = read_plan(cfg.manifests_dir / "plan_audio.parquet")
    if plan_df.empty:
        return []
    sub = plan_df[plan_df["source"] == "insectset"]
    items: list[Item] = []
    for _, r in sub.iterrows():
        sk = sanitize_ntfs_component(str(r["species_key"]))
        iid = sanitize_ntfs_component(str(r["item_id"]))
        items.append(
            Item(
                source="insectset",
                item_id=str(r["item_id"]),
                url=str(r["url"]),  # relative repo path
                local_path=f"bronze/insectset/audio/{sk}/{iid}.flac",
                role=str(r["role"]),
                split=str(r["split"]),
                species_raw=str(r.get("species_raw") or ""),
                species_key=str(r["species_key"]),
                scientific_name=str(r.get("scientific_name") or ""),
                gbif_key=int(r["gbif_key"]) if pd.notna(r.get("gbif_key")) else None,
                licence=normalize_licence(str(r.get("licence") or "")) or "CC-BY-4.0",
                attribution=f"InsectSet459 ({r.get('group_id') or 'recordist'})",
                group_id=str(r.get("group_id") or r["item_id"]),
            )
        )
    return items


def fetch(cfg: Config, items: list[Item], opts: RunOptions) -> RunResult:
    from huggingface_hub import hf_hub_download

    res = RunResult()
    selected = items[: opts.limit] if opts.limit is not None else items
    if opts.dry_run:
        print(f"[dry-run] insectset: {len(selected)} clips -> bronze/insectset/audio/")
        res.skipped = len(selected)
        return res

    repo = cfg.sources.get("insectset", {}).get("hf_repo", "academic-datasets/InsectSet459")
    token = cfg.env("HF_TOKEN") or None
    manifest = Manifest(cfg.manifests_dir / "insectset.parquet")
    log = JsonlLogger(cfg.logs_dir / "insectset.jsonl", cfg.secret_values())
    ver = extractor_version(cfg.repo_root)
    max_s = int(opts.max_seconds or 60)

    for it in selected:
        dest = cfg.resolve_path(it.local_path)
        if not opts.force and dest.exists() and dest.stat().st_size > 0:
            info = verify_audio(dest)
            if info.ok:
                manifest.upsert(
                    base_manifest_row(
                        cfg,
                        it,
                        ver,
                        status="skipped",
                        sha256=sha256_file(dest),
                        nbytes=dest.stat().st_size,
                        content_type="audio/flac",
                        duration_s=info.duration_s,
                        sample_rate=info.sample_rate,
                    )
                )
                res.record(it.role, "skipped")
                continue
        try:
            tmp_dir = cfg.state_dir / "insectset_tmp"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            local_raw = hf_hub_download(
                repo_id=repo,
                repo_type="dataset",
                filename=it.url,
                local_dir=str(tmp_dir),
                token=token,
            )
            ok, trimmed, err = trim_to_flac(Path(local_raw), dest, max_seconds=max_s)
            if not ok:
                raise RuntimeError(err)
            info = verify_audio(dest)
            manifest.upsert(
                base_manifest_row(
                    cfg,
                    it,
                    ver,
                    status="ok",
                    sha256=sha256_file(dest),
                    nbytes=dest.stat().st_size,
                    content_type="audio/flac",
                    duration_s=info.duration_s,
                    sample_rate=info.sample_rate,
                    extra={"trimmed": trimmed},
                )
            )
            res.record(it.role, "ok", dest.stat().st_size)
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
            manifest.upsert(base_manifest_row(cfg, it, ver, status="failed", sha256="", nbytes=0, content_type="audio/flac", error=err))
            res.record(it.role, "failed")
            res.failures.append({"item_id": it.item_id, "error": err})
            log.error("insectset", "item_failed", path=it.url, error=err)

    manifest.save()
    return res
