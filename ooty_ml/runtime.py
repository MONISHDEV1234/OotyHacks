"""Pick where models run, from what this machine actually has.

`auto` uses the GPU only if CUDA works and enough VRAM is free for the image models
(BioCLIP 2 fp16 + MegaDetector peaked at ~1 GB in T0), otherwise the CPU. Audio (Perch 2 ONNX)
always runs on the CPU. Nothing here needs the network.
"""

from __future__ import annotations

import os

MIN_FREE_VRAM_GB = 1.5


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
