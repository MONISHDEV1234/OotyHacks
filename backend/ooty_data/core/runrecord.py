"""Run records for reproducibility."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ooty_data.core.config import Config
from ooty_data.core.log import utc_now_iso


def get_git_commit(repo_root: Path) -> str:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        )
        return out.strip()
    except Exception:
        return "unknown"


def git_state(repo_root: Path) -> dict[str, Any]:
    """The full commit, and whether tracked files differ from it (untracked files don't count). None outside git."""

    def git(*a: str) -> str | None:
        try:
            r = subprocess.run(["git", "-C", str(repo_root), *a], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return None
        return r.stdout.strip() if r.returncode == 0 else None

    commit = git("rev-parse", "HEAD")
    changed = git("status", "--porcelain", "--untracked-files=no") if commit else None
    return {"git_commit": commit or None, "git_dirty": None if changed is None else bool(changed)}


def model_record(cfg: dict[str, Any], repo_root: Path, **inputs: Any) -> dict[str, Any]:
    """What produced a model's numbers: when, the code version, the settings, the seed and the input hashes.

    One shape for the photo, sound and Ghost models; it is copied onto their cards on /api/metrics (`made_by`)."""
    return {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        **git_state(repo_root),
        "config_sha256": hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest(),
        **inputs,
        "seed": cfg["seed"],
    }


def extractor_version(repo_root: Path) -> str:
    from ooty_data import __version__

    return f"{__version__}+{get_git_commit(repo_root)}"


def installed_package_versions(pkgs: tuple[str, ...] = ()) -> dict[str, str]:
    targets = pkgs or (
        "torch",
        "numpy",
        "pandas",
        "pyarrow",
        "requests",
        "soundfile",
        "librosa",
        "Pillow",
        "huggingface_hub",
        "kaggle",
    )
    out: dict[str, str] = {}
    for p in targets:
        try:
            out[p] = importlib.metadata.version(p)
        except importlib.metadata.PackageNotFoundError:
            continue
    return out


def read_frozen_split_hash(cfg: Config) -> str | None:
    state_file = cfg.state_dir / "split_hash.json"
    if not state_file.exists():
        return None
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
        return str(data.get("split_hash")) if data.get("split_hash") else None
    except Exception:
        return None


def write_run_record(
    cfg: Config,
    step: str,
    *,
    started_at: str,
    args: dict[str, Any],
    counts: dict[str, Any],
    bytes_downloaded: int = 0,
    split_hash: str | None = None,
    notes: str = "",
) -> Path:
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = cfg.runs_dir / f"{step}-{ts}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "step": step,
        "started_at": started_at,
        "ended_at": utc_now_iso(),
        "git_commit": get_git_commit(cfg.repo_root),
        "config_sha256": cfg.config_sha256,
        "split_hash": split_hash or read_frozen_split_hash(cfg),
        "seed": cfg.seed,
        "args": args,
        "counts": counts,
        "bytes_downloaded": int(bytes_downloaded),
        "package_versions": installed_package_versions(),
        "notes": notes,
    }
    out_path.write_text(json.dumps(record, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    return out_path
