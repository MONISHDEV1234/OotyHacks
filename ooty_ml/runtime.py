"""Pick where models run, from what this machine actually has.

`auto` uses the GPU only if CUDA works and enough VRAM is free for the image models
(BioCLIP 2 fp16 + MegaDetector peaked at ~1 GB in T0), otherwise the CPU. Audio (Perch 2 ONNX)
always runs on the CPU. Nothing here needs the network.
"""

from __future__ import annotations

import os
from pathlib import Path

MIN_FREE_VRAM_GB = 1.5

# Libraries that silently reach the network when a weight is not in their cache.
_OFFLINE_FLAGS = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE")
_FALSEY = ("0", "false", "no", "off", "")


def is_offline() -> bool:
    """True unless OOTY_OFFLINE is explicitly switched off.

    Offline is the default on purpose: the bonus mission requires core processing to work
    offline, and a demo must never block on a network call. The extraction commands, which
    genuinely need the internet, set OOTY_OFFLINE=0 (see the Makefile).
    """
    return os.environ.get("OOTY_OFFLINE", "1").strip().lower() not in _FALSEY


def apply_offline_mode(models_dir: Path | str | None = None) -> bool:
    """Point the model libraries at the local cache, and in offline mode stop them downloading.

    `python -m ooty_data weights` downloads into models/hf and models/torch, but inference used
    to leave HF_HOME and TORCH_HOME unset, so the loaders looked in the default user cache
    instead and could re-download weights that were already on disk. Setting them here makes
    both halves agree.

    Returns whether offline mode is on. Call before importing torch/transformers/open_clip.
    """
    if models_dir is not None:
        md = Path(models_dir)
        os.environ.setdefault("HF_HOME", str(md / "hf"))
        os.environ.setdefault("TORCH_HOME", str(md / "torch"))
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    offline = is_offline()
    if offline:
        for flag in _OFFLINE_FLAGS:
            os.environ.setdefault(flag, "1")
    return offline


def resolve_device(pref: str = "auto", *, min_free_gb: float = MIN_FREE_VRAM_GB) -> tuple[str, str]:
    """Returns (device, reason)."""
    import torch

    pref = (pref or "auto").lower()
    if pref not in ("auto", "cuda", "cpu"):
        raise ValueError(f"device must be auto, cuda or cpu, not {pref!r}")
    if pref == "cpu":
        return "cpu", "requested"
    if not torch.cuda.is_available():
        if pref == "cuda":
            raise RuntimeError("--device cuda requested but CUDA is not available")
        return "cpu", "no CUDA"
    free, total = torch.cuda.mem_get_info()
    free_gb = free / 1e9
    if pref == "auto" and free_gb < min_free_gb:
        return "cpu", f"only {free_gb:.1f} GB VRAM free (< {min_free_gb})"
    return "cuda", f"{free_gb:.1f} of {total / 1e9:.1f} GB VRAM free"


def set_cpu_threads(n: int | None = None) -> int:
    """Use physical cores (not hyper-threads) for torch on CPU; respects OOTY_THREADS."""
    import torch

    n = n or int(os.environ.get("OOTY_THREADS", 0)) or max(1, (os.cpu_count() or 2) // 2)
    torch.set_num_threads(n)
    return n
