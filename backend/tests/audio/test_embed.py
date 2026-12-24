"""Sound handling, checked against sounds whose right answer can be worked out. The network itself is not needed."""

from __future__ import annotations

import io
import shutil
import wave
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from ooty_audio import embed

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")

RATE = 32000


def wav(a: np.ndarray, rate: int) -> bytes:
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((a * 32767).astype("<i2").tobytes())
    return f.getvalue()


def tone(hz: float, seconds: float, rate: int = RATE, amp: float = 0.5) -> np.ndarray:
    return (amp * np.sin(2 * np.pi * hz * np.arange(int(rate * seconds)) / rate)).astype(np.float32)


@needs_ffmpeg
@pytest.mark.parametrize("as_file", [True, False])
def test_decode_keeps_pitch_and_length_at_the_new_rate(tmp_path, as_file):
    raw = wav(tone(1000, 2, 44100), 44100)
    (tmp_path / "a.wav").write_bytes(raw)
    a = embed.decode(tmp_path / "a.wav" if as_file else raw, RATE, 60)
    assert abs(len(a) - 2 * RATE) < 200
    assert abs(np.abs(np.fft.rfft(a)).argmax() * RATE / len(a) - 1000) < 2


@needs_ffmpeg
def test_decode_stops_at_the_limit_and_refuses_junk():
    assert len(embed.decode(wav(tone(500, 4), RATE), RATE, 1)) == RATE
    with pytest.raises(ValueError, match="no sound"):
        embed.decode(b"this is not a sound", RATE, 1)


def test_windows_cover_the_sound():
    w, s = embed.windows(np.ones(30, np.float32), 100, 5)
    assert w.shape == (1, 100) and w[0, 35:65].all() and w.sum() == 30
    w, s = embed.windows(np.arange(250, dtype=np.float32), 100, 5)
    assert list(s) == [0, 100, 150] and w[2, -1] == 249
    assert list(embed.windows(np.arange(210, dtype=np.float32), 100, 5)[1]) == [0, 100]  # a tiny rest is dropped
    assert len(embed.windows(np.ones(5000, np.float32), 100, 5)[0]) == 5


def test_noise_is_added_at_the_asked_strength():
    rng = np.random.default_rng(0)
    w, n = tone(800, 5), rng.normal(0, 0.01, 5 * RATE).astype(np.float32)
    for db in (0, 10):
        added = embed.add_noise(w, n, db) - w
        assert 10 * np.log10((w**2).mean() / (added**2).mean()) == pytest.approx(db, abs=0.01)


def test_level_sets_the_peak_and_survives_silence():
    out = embed.level(np.stack([tone(300, 5, amp=0.01), np.zeros(5 * RATE, np.float32)]), 0.25)
    assert np.abs(out[0]).max() == pytest.approx(0.25, rel=1e-3) and not out[1].any()


def test_labels_match_whole_names_only():
    names = ["rusa unicolor", "rusa timorensis", "rusargus x", "sus scrofa"]
    assert embed.Perch.match(names, ["rusa"]) == [0, 1]
    with pytest.raises(ValueError, match="no label"):
        embed.Perch.match(names, ["cuon"])


@needs_ffmpeg
def test_a_stopped_run_goes_on_and_an_unreadable_file_is_reported(tmp_path, monkeypatch):
    seen = []

    class Net:
        def __init__(self, *_):
            pass

        def __call__(self, w):
            seen.append(len(w))
            return {"x": np.ones((len(w), 4)), "own": np.ones((len(w), 2)), "rest": np.ones((len(w), 3))}

    monkeypatch.setattr(embed, "Perch", Net)
    cfg = {"encoder": {"rate": RATE, "seconds": 5, "most_windows": 3}, "work": "w"}
    m = pd.DataFrame({"id": [f"r{i}" for i in range(120)]})
    raw = wav(tone(700, 12), RATE)
    read = lambda row: b"junk" if row.id == "r5" else raw  # noqa: E731
    got = embed.run(cfg, tmp_path, m, read, "t")
    assert got["recordings"] == 119 and got["windows"] == 119 * 3 and list(got["unreadable"]) == ["r5"]
    n = len(seen)
    embed.run(cfg, tmp_path, m, read, "t")
    assert len(seen) == n
    d = np.load(tmp_path / "w" / "windows_t.npz")
    assert len(d["x"]) == len(d["id"]) == len(d["start"]) == 119 * 3


def test_mixing_repeats_for_the_same_recording_and_keeps_the_loudest_windows(monkeypatch):
    bank = np.random.default_rng(1).normal(0, 0.1, (4, 100)).astype(np.float32)
    monkeypatch.setattr(embed, "noise_bank", lambda *_: bank)
    change = embed.mixer({"seed": 1}, None, "train", [0, 15], 2)
    w = np.stack([np.full(100, v, np.float32) for v in (0.1, 0.9, 0.5)])
    a, s = change(SimpleNamespace(id="a"), w, np.array([0, 100, 200]))
    b, _ = change(SimpleNamespace(id="a"), w, np.array([0, 100, 200]))
    assert list(s) == [100, 200] and np.array_equal(a, b)


def test_usage_reporting_is_off():
    """ONNX Runtime must not contact its maker: the switch counts only if it is set before the library loads."""
    import os

    assert os.environ["ORT_DISABLE_TELEMETRY"] == "1"
