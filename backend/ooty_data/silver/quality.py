"""Signal-quality features (backend/backendDocs/02 § 1 `quality.parquet`, card quality-features). Non-ML, deterministic.

Default formulas; C may tune constants but they stay deterministic and documented in 02.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter

from ooty_data.gold.media import SR, stft

WIN_S = 5.0
# Normalisation constants: replace with values measured on ESC-50 rain/wind clips (step log records them)
RAIN_REF = 0.35
WIND_REF = 0.6
BLUR_P5, BLUR_P95 = 5.0, 400.0  # Laplacian variance percentiles on WCS frames (replace when measured)


def audio_quality(y: np.ndarray, sr: int = SR) -> dict:
    y = np.asarray(y, dtype=np.float32)
    if y.size == 0:
        return {
            "snr_db": 0.0,
            "clipping_ratio": 0.0,
            "rain_energy": 0.0,
            "wind_energy": 0.0,
            "spectral_flatness": 0.0,
            "q_audio": 0.0,
        }
    clipping = float(np.mean(np.abs(y) >= 0.999))
    frame = int(0.02 * sr)
    snrs = []
    step = int(WIN_S * sr)
    for s in range(0, max(1, len(y) - frame), step):
        seg = y[s : s + step]
        n = len(seg) // frame
        if n < 4:
            continue
        e = (seg[: n * frame].reshape(n, frame) ** 2).mean(axis=1) + 1e-12
        snrs.append(10 * np.log10(np.percentile(e, 90) / np.percentile(e, 10)))
    snr = float(np.median(snrs)) if snrs else 0.0

    mag = np.abs(stft(y)) + 1e-10  # [frames, bins] at 32 kHz grid
    freqs = np.linspace(0, sr / 2, mag.shape[1])
    power = mag**2
    total = power.sum(axis=1) + 1e-12
    flat = np.exp(np.log(mag).mean(axis=1)) / mag.mean(axis=1)
    rain_band = (freqs >= 1000) & (freqs <= 8000)
    rain_raw = float(np.mean((power[:, rain_band].sum(axis=1) / total) * (flat > 0.3)))
    wind_raw = float(np.mean(power[:, freqs < 300].sum(axis=1) / total))
    q = max(0.0, min(1.0, snr / 20.0)) * (1.0 - clipping)
    return {
        "snr_db": round(snr, 2),
        "clipping_ratio": round(clipping, 5),
        "rain_energy": round(min(1.0, rain_raw / RAIN_REF), 4),
        "wind_energy": round(min(1.0, wind_raw / WIND_REF), 4),
        "spectral_flatness": round(float(flat.mean()), 4),
        "q_audio": round(q, 4),
    }


def image_quality(img: Image.Image, boxes: list[dict] | None = None) -> dict:
    rgb = np.asarray(img.convert("RGB"), dtype=np.float32)
    grey = (
        np.asarray(
            img.convert("L").filter(ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], 1, 128)), dtype=np.float32
        )
        - 128
    )
    lap_var = float(grey.var())
    blur = (np.log(max(lap_var, 1e-3)) - np.log(BLUR_P5)) / (np.log(BLUR_P95) - np.log(BLUR_P5))
    blur = float(min(1.0, max(0.0, blur)))
    brightness = float(rgb.mean() / 255.0)
    ir = bool(np.abs(rgb[..., 0] - rgb[..., 1]).mean() + np.abs(rgb[..., 1] - rgb[..., 2]).mean() < 3.0)
    brightness_ok = 1.0 - abs(brightness - 0.5)
    out = {"blur": round(blur, 4), "brightness": round(brightness, 4), "ir": ir, "laplacian_var": round(lap_var, 2)}
    if boxes is not None:
        w, h = img.size
        cov = min(1.0, sum(b["w"] * b["h"] for b in boxes) / float(w * h)) if boxes else 0.0
        out["box_coverage"] = round(cov, 5)
        out["q_image"] = round(blur * brightness_ok * (0.5 + 0.5 * min(cov / 0.05, 1.0)), 4)
    else:
        out["q_image"] = round(blur * brightness_ok, 4)
    return out
