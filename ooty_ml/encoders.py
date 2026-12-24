"""Frozen encoder loaders for T0, T2, T12, and inference."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import torch

from ooty_ml.runtime import apply_offline_mode


def load_bioclip2(models_dir: Path, device: str = "cuda") -> tuple[Any, Any]:
    """Load frozen BioCLIP 2 from local snapshot directory."""
    offline = apply_offline_mode(models_dir)
    import open_clip

    b2_dir = models_dir / "bioclip2"
    if (b2_dir / "open_clip_model.safetensors").exists():
        model_ref = f"local-dir:{b2_dir}"
    elif offline:
        # Falling through to the hub here used to turn a missing weight into a silent download,
        # which on a demo machine with no network is a hang rather than an error.
        raise FileNotFoundError(
            f"BioCLIP 2 weights not found at {b2_dir}. Offline mode is on, so they will not be "
            f"downloaded. Run `python -m ooty_data weights`, or set OOTY_OFFLINE=0 to allow it."
        )
    else:
        model_ref = "hf-hub:imageomics/bioclip-2"
    model, _, preprocess = open_clip.create_model_and_transforms(model_ref)
    if device == "cuda" and torch.cuda.is_available():
        model = model.half().cuda()
    model.eval()
    for p in model.parameters():
        p.requires_grad_(False)
    return model, preprocess


def load_bioclip2_tokenizer() -> Any:
    import open_clip

    return open_clip.get_tokenizer("ViT-L-14")


def load_megadetector(device: str = "cuda", version: str = "MDV6-yolov10-c",
                      models_dir: Path | None = None) -> Any:
    """Load frozen MegaDetector v6 via PytorchWildlife.

    `pretrained=True` fetches the weight from the hub on a cache miss. Passing models_dir points
    the cache at models/ (where `ooty_data weights` puts it) and, in offline mode, turns a cache
    miss into a clear error instead of a stalled download.
    """
    apply_offline_mode(models_dir)
    from PytorchWildlife.models import detection as pw_det

    dev = device if (device == "cuda" and torch.cuda.is_available()) else "cpu"
    return pw_det.MegaDetectorV6(device=dev, pretrained=True, version=version)


def load_clap_model(models_dir: Path, which: str = "animalclap", device: str = "cuda") -> tuple[Any, Any]:
    """Load frozen AnimalCLAP or BioLingual ClapModel + ClapProcessor."""
    from transformers import ClapModel, ClapProcessor

    bl_dir = models_dir / "biolingual"
    proc = ClapProcessor.from_pretrained(str(bl_dir), local_files_only=True)
    mod = ClapModel.from_pretrained(str(bl_dir), local_files_only=True)
    if which == "animalclap":
        ckpt = models_dir / "animalclap" / "animalclap_epoch020.pth"
        sd = torch.load(str(ckpt), map_location="cpu", weights_only=False)
        mapped = {k[len("backbone."):]: v for k, v in sd.items() if k.startswith("backbone.")}
        mod.load_state_dict(mapped, strict=False)
    if device == "cuda" and torch.cuda.is_available():
        mod = mod.half().cuda()
    mod.eval()
    for p in mod.parameters():
        p.requires_grad_(False)
    return mod, proc


def load_perch2_onnx() -> Any:
    """Load frozen Perch 2.0 ONNX via bioacoustics-model-zoo."""
    import bioacoustics_model_zoo as bmz

    return bmz.Perch2ONNX()


def l2_normalize(x: np.ndarray, axis: int = -1, eps: float = 1e-12) -> np.ndarray:
    norm = np.linalg.norm(x, axis=axis, keepdims=True)
    return x / np.maximum(norm, eps)
