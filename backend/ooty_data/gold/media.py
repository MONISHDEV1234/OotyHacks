"""Media rendering (backend/backendDocs/05 § 3). Display-only signal processing, never model input.

Spectrogram settings must match frontend/frontendDocs/04 § 4 so overlays line up:
32 kHz mono, STFT n_fft=1024 hop=320 (100 frames/s) Hann, 128 HTK mel bands 50–16000 Hz,
power→dB (ref=max, clipped to −80 dB), width = duration·100 px, height 256 px, magma, WebP.
"""

from __future__ import annotations

import hashlib
import io
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image, ImageOps
from scipy.signal import resample_poly

from ooty_data.gold._magma import MAGMA_HEX

SR = 32_000
N_FFT = 1024
HOP = 320
N_MELS = 128
F_MIN = 50.0
F_MAX = 16_000.0
PX_PER_S = 100
HEIGHT = 256
TOP_DB = 80.0
RENDER_VERSION = "spec-v1"  # bump when any setting changes → new URLs

SPEC_META = {
    "px_per_s": PX_PER_S,
    "height_px": HEIGHT,
    "f_min": F_MIN,
    "f_max": F_MAX,
    "scale": "mel_htk",
    "colormap": "magma",
}

_LUT = np.array([[int(h[i : i + 2], 16) for i in (0, 2, 4)] for h in MAGMA_HEX], dtype=np.uint8)


# ------------------------------------------------------------------ maths
def hz_to_mel(f):
    return 2595.0 * np.log10(1.0 + np.asarray(f, dtype=np.float64) / 700.0)


def mel_to_hz(m):
    return 700.0 * (10.0 ** (np.asarray(m, dtype=np.float64) / 2595.0) - 1.0)


def freq_to_y(f: float) -> float:
    """Pixel row (0 = top) of frequency f in a rendered spectrogram (the overlay formula)."""
    lo, hi = hz_to_mel(F_MIN), hz_to_mel(F_MAX)
    return float(HEIGHT * (1.0 - (hz_to_mel(f) - lo) / (hi - lo)))


@lru_cache(maxsize=1)
def mel_filterbank() -> np.ndarray:
    """Triangular HTK mel filterbank [N_MELS, N_FFT//2+1], Slaney-style area normalisation."""
    freqs = np.linspace(0, SR / 2, N_FFT // 2 + 1)
    mel_pts = np.linspace(hz_to_mel(F_MIN), hz_to_mel(F_MAX), N_MELS + 2)
    hz_pts = mel_to_hz(mel_pts)
    fb = np.zeros((N_MELS, freqs.size))
    for i in range(N_MELS):
        lo, c, hi = hz_pts[i], hz_pts[i + 1], hz_pts[i + 2]
        up = (freqs - lo) / (c - lo)
        down = (hi - freqs) / (hi - c)
        fb[i] = np.maximum(0, np.minimum(up, down)) * (2.0 / (hi - lo))
    return fb


def stft(y: np.ndarray) -> np.ndarray:
    """Complex STFT [frames, bins], centred (reflect padding) so frame i is at t = i·HOP/SR."""
    y = np.pad(y.astype(np.float32), (N_FFT // 2, N_FFT // 2), mode="reflect")
    n = 1 + (len(y) - N_FFT) // HOP
    idx = np.arange(N_FFT)[None, :] + HOP * np.arange(n)[:, None]
    win = np.hanning(N_FFT + 1)[:-1].astype(np.float32)
    return np.fft.rfft(y[idx] * win, axis=1)


def istft(spec: np.ndarray, length: int) -> np.ndarray:
    """Inverse of `stft` by weighted overlap-add."""
    win = np.hanning(N_FFT + 1)[:-1]
    frames = np.fft.irfft(spec, n=N_FFT, axis=1) * win
    n = frames.shape[0]
    out = np.zeros(N_FFT + HOP * (n - 1))
    norm = np.zeros_like(out)
    for i in range(n):
        s = i * HOP
        out[s : s + N_FFT] += frames[i]
        norm[s : s + N_FFT] += win**2
    out /= np.maximum(norm, 1e-8)
    out = out[N_FFT // 2 : N_FFT // 2 + length]
    return np.pad(out, (0, max(0, length - len(out))))


def load_audio(path: str | Path, sr: int = SR) -> np.ndarray:
    """Mono float32 at `sr`. Uses soundfile; falls back to ffmpeg for mp3 and other formats."""
    try:
        y, file_sr = sf.read(str(path), dtype="float32", always_2d=True)
        y = y.mean(axis=1)
    except Exception:
        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"],
            check=True,
            capture_output=True,
        ).stdout
        return np.frombuffer(raw, dtype=np.float32).copy()
    if file_sr != sr:
        g = np.gcd(int(file_sr), sr)
        y = resample_poly(y, sr // g, int(file_sr) // g).astype(np.float32)
    return y


def mel_db(y: np.ndarray) -> np.ndarray:
    """Mel power spectrogram in dB [N_MELS, frames], ref = max, clipped to −TOP_DB."""
    power = np.abs(stft(y)) ** 2
    mel = mel_filterbank() @ power.T
    db = 10.0 * np.log10(np.maximum(mel, 1e-10))
    db -= db.max() if db.size else 0.0
    return np.maximum(db, -TOP_DB)


def spectrogram_image(y: np.ndarray) -> Image.Image:
    duration = len(y) / SR
    db = mel_db(y)
    norm = ((db + TOP_DB) / TOP_DB * 255.0).clip(0, 255).astype(np.uint8)[::-1]  # low freq at bottom
    img = Image.fromarray(_LUT[norm], "RGB")
    width = max(1, int(round(duration * PX_PER_S)))
    return img.resize((width, HEIGHT), Image.Resampling.BILINEAR)


# ------------------------------------------------------------------ files
@dataclass
class MediaWriter:
    media_dir: Path
    url_prefix: str = "/media"
    dry: bool = False  # compute URLs only, write nothing (fast fixtures without media)

    def _out(self, kind: str, name: str, key: str, ext: str) -> tuple[Path, str]:
        h = hashlib.sha256(f"{key}|{RENDER_VERSION}".encode()).hexdigest()[:8]
        rel = f"{kind}/{name}_{h}.{ext}"
        path = self.media_dir / rel
        if not self.dry:
            path.parent.mkdir(parents=True, exist_ok=True)
        return path, f"{self.url_prefix}/{rel}"

    def spectrogram(self, name: str, y: np.ndarray, key: str) -> str:
        path, url = self._out("spec", name, key, "webp")
        if not self.dry and not path.exists():
            _atomic_save(spectrogram_image(y), path, "WEBP", quality=80)
        return url

    def mini_spectrogram(self, name: str, y: np.ndarray, key: str) -> str:
        path, url = self._out("spec_mini", name, key, "webp")
        if not self.dry and not path.exists():
            _atomic_save(spectrogram_image(y).resize((160, 48), Image.Resampling.BILINEAR), path, "WEBP", quality=70)
        return url

    def tiles(self, name: str, y: np.ndarray, key: str, tile_s: float = 10.0) -> list[dict]:
        out = []
        step = int(tile_s * SR)
        if self.dry:
            n = max(1, int(np.ceil(len(y) / step)))
            return [
                {
                    "t0": i * tile_s,
                    "t1": min((i + 1) * tile_s, len(y) / SR),
                    "url": self._out(f"tiles/{name}", f"{i * tile_s:06.1f}", key, "webp")[1],
                }
                for i in range(n)
            ]
        for i, start in enumerate(range(0, max(1, len(y)), step)):
            seg = y[start : start + step]
            if len(seg) < SR // 10:
                break
            path, url = self._out(f"tiles/{name}", f"{i * tile_s:06.1f}", key, "webp")
            if not self.dry and not path.exists():
                _atomic_save(spectrogram_image(seg), path, "WEBP", quality=80)
            out.append({"t0": i * tile_s, "t1": i * tile_s + len(seg) / SR, "url": url})
        return out

    def clip(self, name: str, y: np.ndarray, key: str, kind: str = "clip") -> str:
        """Playable audio: Opus in Ogg via ffmpeg; WAV fallback if ffmpeg/opus is unavailable."""
        path, url = self._out(kind, name, key, "ogg")
        if self.dry or path.exists():
            return url
        pcm = (np.clip(y, -1, 1) * 32767).astype("<i2").tobytes()
        try:
            tmp = path.with_suffix(".tmp.ogg")
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-f",
                    "s16le",
                    "-ar",
                    str(SR),
                    "-ac",
                    "1",
                    "-i",
                    "-",
                    "-c:a",
                    "libopus",
                    "-b:a",
                    "64k",
                    str(tmp),
                ],
                input=pcm,
                check=True,
            )
            tmp.replace(path)
            return url
        except (OSError, subprocess.CalledProcessError):
            wpath, wurl = self._out(kind, name, key, "wav")
            if not wpath.exists():
                sf.write(str(wpath), y, SR, subtype="PCM_16")
            return wurl

    def isolated(self, name: str, y: np.ndarray, mask: np.ndarray, key: str) -> str:
        return self.clip(name, isolate(y, mask), key + "|iso", kind="iso")

    def image(self, name: str, img: Image.Image, key: str) -> tuple[str, str]:
        """Display image (long side ≤ 1600, EXIF stripped) and a 320 px WebP thumbnail."""
        img = ImageOps.exif_transpose(img).convert("RGB")
        path, url = self._out("img", name, key, "jpg")
        if not self.dry and not path.exists():
            big = img.copy()
            big.thumbnail((1600, 1600))
            _atomic_save(big, path, "JPEG", quality=85)
        tpath, turl = self._out("thumb", name, key, "webp")
        if not self.dry and not tpath.exists():
            small = img.copy()
            small.thumbnail((320, 320))
            _atomic_save(small, tpath, "WEBP", quality=75)
        return url, turl


def isolate(y: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Apply an ML time-frequency mask (on the `stft` grid, values 0–1) and invert (05 § 3.4)."""
    spec = stft(y)
    m = np.asarray(mask, dtype=np.float32)
    if m.shape != spec.shape:
        raise ValueError(f"mask shape {m.shape} does not match STFT grid {spec.shape}")
    out = istft(spec * np.clip(m, 0, 1), len(y))
    peak = np.abs(out).max()
    return (out / peak * 0.89).astype(np.float32) if peak > 1e-6 else out.astype(np.float32)  # −1 dBFS


def _atomic_save(img: Image.Image, path: Path, fmt: str, **kw) -> None:
    buf = io.BytesIO()
    img.save(buf, fmt, **kw)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(buf.getvalue())
    tmp.replace(path)
