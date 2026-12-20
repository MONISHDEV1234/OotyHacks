import numpy as np

from ooty_data.gold.media import HEIGHT, SR, MediaWriter, freq_to_y, isolate, spectrogram_image, stft


def tone(f, seconds=3.0):
    t = np.arange(int(seconds * SR)) / SR
    return (0.3 * np.sin(2 * np.pi * f * t)).astype(np.float32)


def test_spectrogram_golden_rows_and_size():
    """frontend/frontendDocs/04 § 4: overlays must line up within ±1 px."""
    for f in (500, 1000, 4000, 8000):
        img = spectrogram_image(tone(f))
        assert img.size == (300, HEIGHT)
        row = int(np.argmax(np.asarray(img).sum(axis=2)[:, 150]))
        assert abs(row - freq_to_y(f)) <= 1.0, f


def test_isolation_identity_and_silence():
    y = tone(2000, 2.0) + 0.05 * np.random.default_rng(1).standard_normal(int(2 * SR)).astype(np.float32)
    ones = np.ones(stft(y).shape, dtype=np.float32)
    assert np.corrcoef(isolate(y, ones), y)[0, 1] > 0.99
    assert np.abs(isolate(y, np.zeros_like(ones))).max() < 1e-3


def test_writer_idempotent_and_hashed(tmp_path):
    w = MediaWriter(tmp_path)
    y = tone(1000, 1.0)
    u1 = w.spectrogram("aud_1", y, "k1")
    u2 = w.spectrogram("aud_1", y, "k1")
    u3 = w.spectrogram("aud_1", y, "k2")
    assert u1 == u2 != u3 and (tmp_path / u1.removeprefix("/media/")).exists()
    dry = MediaWriter(tmp_path / "dry", dry=True)
    assert dry.spectrogram("aud_1", y, "k1").startswith("/media/spec/") and not (tmp_path / "dry").exists()
