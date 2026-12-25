"""The model download script, on small files and file:// addresses: no network."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import get_models as g

REPO = Path(__file__).resolve().parents[3]


def fill(root: Path, text: str) -> None:
    for pattern in g.TRAINED:
        p = root / pattern.replace("*", "one")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"{text} {pattern}")


def release(maker: Path, clone: Path) -> dict:
    """What publishing and pulling do: the clone gets the lock file, and the bundle has an address."""
    lock = g.read(maker / g.LOCK)
    lock["bundle"]["url"] = (maker / g.BUNDLES / lock["bundle"]["file"]).as_uri()
    g.write(clone / g.LOCK, lock)
    return lock


@pytest.fixture
def places(tmp_path):
    maker, clone = tmp_path / "maker", tmp_path / "clone"
    fill(maker, "v1")
    net = tmp_path / "net.onnx"
    net.write_bytes(b"network" * 1000)
    want = {"url": net.as_uri(), "bytes": net.stat().st_size, "sha256": g.digest(net)}
    g.write(maker / g.LOCK, {"repo": "team/repo", "networks": {"models/net.onnx": want}})
    assert g.main(["pack", "--root", str(maker)]) == 0
    release(maker, clone)
    return maker, clone


def run(cmd: str, root: Path, *more: str) -> int:
    return g.main([cmd, "--root", str(root), *more])


def test_a_clone_gets_everything(places):
    maker, clone = places
    assert run("check", clone) == 1
    assert run("get", clone) == 0 and run("check", clone) == 0
    assert (clone / "data/photo/head.npz").read_text() == (maker / "data/photo/head.npz").read_text()
    assert (clone / "models/net.onnx").stat().st_size == 7000


def test_data_and_models_can_be_on_different_disks(places, monkeypatch):
    """Two Docker volumes: a file cannot be moved from data/ to models/, only copied."""
    _, clone = places
    move = Path.replace

    def across(self, target):
        if self.relative_to(clone).parts[0] != Path(target).relative_to(clone).parts[0]:
            raise OSError(18, "Invalid cross-device link")
        return move(self, target)

    monkeypatch.setattr(Path, "replace", across)
    assert run("get", clone) == 0 and run("check", clone) == 0


def test_a_new_version_replaces_the_old_one(places, capsys):
    maker, clone = places
    run("get", clone)
    old = g.read(maker / g.LOCK)["bundle"]["tag"]
    (maker / "data/audio/head.npz").write_text("v2")
    assert run("pack", maker) == 0
    assert release(maker, clone)["bundle"]["tag"] != old
    assert run("check", clone) == 1
    capsys.readouterr()
    assert run("get", clone) == 0
    assert "1 installed" in capsys.readouterr().out  # only what changed
    assert (clone / "data/audio/head.npz").read_text() == "v2"


def test_own_training_is_never_overwritten(places):
    _, clone = places
    run("get", clone)
    mine = clone / "data/photo/head.npz"
    mine.write_text("my own")
    assert run("get", clone) == 0 and mine.read_text() == "my own"
    assert run("get", clone, "--replace-mine") == 0
    assert mine.read_text().startswith("v1") and mine.with_name("head.npz.mine").read_text() == "my own"


def test_packing_twice_gives_the_same_bundle(places):
    maker, _ = places
    before = (maker / g.LOCK).read_text()
    next((maker / g.BUNDLES).glob("*.zip")).unlink()
    assert run("pack", maker) == 0 and (maker / g.LOCK).read_text() == before


def test_a_wrong_download_is_refused(places, capsys):
    _, clone = places
    lock = g.read(clone / g.LOCK)
    lock["networks"]["models/net.onnx"]["sha256"] = "0" * 64
    g.write(clone / g.LOCK, lock)
    assert run("get", clone) == 1
    assert "not the recorded version" in capsys.readouterr().err
    assert not list((clone / "models").glob("net.onnx*"))


def test_a_broken_connection_goes_on_by_itself(places, monkeypatch):
    _, clone = places
    net = clone.parent / "net.onnx"
    whole, asked = net.read_bytes(), []

    def broken(url, part, have, size, name):
        asked.append(have)
        with part.open("ab") as f:
            f.write(whole[have : have + 3000])
        raise ConnectionResetError("connection lost")

    monkeypatch.setattr(g, "WAIT", 0)
    monkeypatch.setattr(g, "fetch", broken)
    want = g.read(clone / g.LOCK)["networks"]["models/net.onnx"]
    g.download("https://example.org/net", clone / "models/net.onnx", want)
    assert asked == [0, 3000, 6000] and (clone / "models/net.onnx").read_bytes() == whole


def test_a_dead_server_is_given_up(places, monkeypatch):
    _, clone = places
    asked = []

    def dead(*a):
        asked.append(1)
        raise TimeoutError("timed out")

    monkeypatch.setattr(g, "WAIT", 0)
    monkeypatch.setattr(g, "fetch", dead)
    want = g.read(clone / g.LOCK)["networks"]["models/net.onnx"]
    with pytest.raises(g.Problem, match="goes on where it stopped"):
        g.download("https://example.org/net", clone / "models/net.onnx", want)
    assert len(asked) == g.TRIES


def test_pack_stops_when_a_file_is_missing(places):
    maker, _ = places
    (maker / "data/taxon/taxa.json").unlink()
    assert run("pack", maker) == 1


def test_the_committed_lock_file():
    lock = json.loads((REPO / g.LOCK).read_text())
    for want in (*lock["networks"].values(), lock["bundle"]):
        assert want["url"].startswith("https://")
    for want in (*lock["networks"].values(), *lock["trained"].values(), lock["bundle"]):
        assert re.fullmatch("[0-9a-f]{64}", want["sha256"]) and want["bytes"] > 0
    assert f"/{lock['repo']}/releases/download/{lock['bundle']['tag']}/" in lock["bundle"]["url"]
    for pattern in g.TRAINED:
        assert any(Path(n).match(pattern) for n in lock["trained"]), pattern
    assert not any("ghost" in n for n in lock["trained"])  # organiser data stays inside the team
