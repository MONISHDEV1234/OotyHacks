"""Get the trained models after cloning, and keep them up to date. Needs only Python 3.10+, no packages.

    python backend/get_models.py            download what is missing or has a newer version (same as `make models`)
    python backend/get_models.py check      say what is missing or different; changes nothing
    python backend/get_models.py pack       after training: bundle our trained files and update the lock file
    python backend/get_models.py publish    upload that bundle as a GitHub release (needs `gh`, and push rights)

The lock file, backend/config/models.lock.json, is in git. It names every file with its size and SHA-256, so a clone
always gets the models that belong to its code. The files themselves are never committed. Ready-made networks come from
their own publishers; our trained files come from a release of this repository.

The Ghost Population results are not included: they are made from organiser data, which stays inside the team.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = "backend/config/models.lock.json"
INSTALLED = "data/models_installed.json"  # what this script put here: anything else is the person's own work
BUNDLES = "data/model_bundles"
AGENT = "ooty-hacks-research/0.1"
TRIES, WAIT = 5, 5  # tries in a row that bring nothing before giving up; seconds between them
BUSY = (429, 500, 502, 503, 504)  # answers of a server that may work again soon
# Everything the live models read that we made or that has no fixed public address.
TRAINED = (
    "data/photo/head.npz",
    "data/audio/head.npz",
    "data/audio/noise_kind.npz",
    "data/place/rules.json",
    "data/place/parts/*.parquet",
    "data/taxon/family_at.json",
    "data/taxon/taxa.json",
    "data/taxon/photo_families.npz",
    "data/bronze/lila/meta/lila-taxonomy-mapping_release.csv",
    "models/perch2/labels.csv",
    "data/wide/photo_names.npz",
    "data/wide/photo_rule.json",
    "data/wide/photo_second.npz",
    "data/wide/sound_names.npz",
    "data/wide/sound_rule.json",
)


class Problem(Exception):
    """Something the person can act on: shown without a traceback."""


def digest(path: Path) -> str:
    with path.open("rb") as f:
        h = hashlib.sha256()
        while block := f.read(1 << 20):
            h.update(block)
        return h.hexdigest()


def same(path: Path, want: dict) -> bool:
    return path.is_file() and path.stat().st_size == want["bytes"] and digest(path) == want["sha256"]


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def download(url: str, dest: Path, want: dict) -> None:
    """Resumes a stopped download, also when the connection breaks. The file only gets its real name once its
    checksum is right."""
    part = dest.with_name(dest.name + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    have = part.stat().st_size if part.exists() else 0
    if have > want["bytes"]:
        part.unlink()
        have = 0
    failed = 0
    while have < want["bytes"]:
        why = "the download stopped early"
        try:
            fetch(url, part, have, want["bytes"], dest.name)
        except urllib.error.HTTPError as e:
            if e.code not in BUSY:
                raise Problem(f"{url}: {e.code} {e.reason}") from e
            why = f"{e.code} {e.reason}"
        except (OSError, http.client.HTTPException) as e:
            why = str(e) or type(e).__name__
        now = part.stat().st_size if part.exists() else 0
        if now >= want["bytes"]:
            break
        failed = 0 if now > have else failed + 1  # only tries that brought nothing count
        have = now
        if failed >= TRIES:
            raise Problem(f"{url}: {why}. Run the same command again: it goes on where it stopped.")
        print(f"  {dest.name}: {why}, going on in {WAIT} s", flush=True)
        time.sleep(WAIT)
    if not same(part, want):
        part.unlink()
        raise Problem(f"{dest.name}: the downloaded file is not the recorded version, so it was removed.")
    part.replace(dest)


def fetch(url: str, part: Path, have: int, size: int, name: str) -> None:
    """One connection: adds to `part` from byte `have` on, or starts again when the server cannot do that."""
    # the address comes from the lock file in git, and the checksum is verified by the caller
    ask = urllib.request.Request(url, headers={"User-Agent": AGENT})  # noqa: S310
    if have:
        ask.add_header("Range", f"bytes={have}-")
    with urllib.request.urlopen(ask, timeout=60) as r:  # noqa: S310
        more = have > 0 and getattr(r, "status", None) == 206
        done, shown = have if more else 0, -1
        with part.open("ab" if more else "wb") as f:
            while block := r.read(1 << 20):
                f.write(block)
                done += len(block)
                if (now := 100 * done // max(size, 1)) >= shown + 10:
                    shown = now
                    print(f"  {name}: {now}% of {size / 1e6:.0f} MB", flush=True)


def outdated(root: Path) -> list[str]:
    """Our trained files that are not the version of the lock file. Quick: the big networks are not read."""
    lock = read(root / LOCK)
    return [n for n, want in lock.get("trained", {}).items() if not same(root / n, want)]


def state(root: Path, lock: dict) -> dict[str, list[str]]:
    """Every locked file: ready, missing, old (put here by this script) or own (made on this computer)."""
    out: dict[str, list[str]] = {"ready": [], "missing": [], "old": [], "own": []}
    installed = read(root / INSTALLED)
    for name, want in {**lock["networks"], **lock["trained"]}.items():
        path = root / name
        if not path.is_file():
            out["missing"].append(name)
        elif same(path, want):
            out["ready"].append(name)
        else:
            out["old" if installed.get(name) == digest(path) else "own"].append(name)
    return out


def get(root: Path, lock: dict, replace_mine: bool = False) -> int:
    now = state(root, lock)
    todo = now["missing"] + now["old"] + (now["own"] if replace_mine else [])
    installed = read(root / INSTALLED)
    # the small bundle first: a problem with it shows at once, not after the big downloads
    ours = [n for n in todo if n in lock["trained"]]
    if ours:
        b = lock["bundle"]
        zipped = root / BUNDLES / b["file"]
        if not same(zipped, b):
            try:
                download(b["url"], zipped, b)
            except Problem as e:
                if " 404 " in str(e):
                    raise Problem(f"{e}\nThis version of the trained files is not published yet: ask the ML team "
                                  "to run `make models-publish`.") from e  # fmt: skip
                raise
        with zipfile.ZipFile(zipped) as z, tempfile.TemporaryDirectory(dir=root / BUNDLES) as tmp:
            for n in ours:  # only names from the lock file are ever written
                fresh = Path(tmp) / "file"
                with z.open(n) as src, fresh.open("wb") as out:
                    shutil.copyfileobj(src, out)
                if not same(fresh, lock["trained"][n]):
                    raise Problem(f"{n}: the bundle and the lock file do not match")
                path = root / n
                path.parent.mkdir(parents=True, exist_ok=True)
                if n in now["own"]:
                    path.replace(path.with_name(path.name + ".mine"))
                part = path.with_name(path.name + ".part")
                shutil.copyfile(fresh, part)  # not a move: data/ and models/ can be on different disks (Docker volumes)
                part.replace(path)
                installed[n] = lock["trained"][n]["sha256"]
        write(root / INSTALLED, installed)
        print(f"our trained files: {len(ours)} installed ({b['tag']})")
    for n in (n for n in todo if n in lock["networks"]):
        want = lock["networks"][n]
        if n in now["own"]:
            (root / n).replace(root / (n + ".mine"))
        download(want["url"], root / n, want)
        installed[n] = want["sha256"]
        write(root / INSTALLED, installed)
        print(f"{n}: installed")
    if now["own"] and not replace_mine:
        print("Kept, because these were made or changed on this computer:\n  " + "\n  ".join(now["own"]))
        print("To use the team's version instead: --replace-mine (yours is kept next to it as *.mine)")
    if not todo:
        print("Nothing to download." if now["own"] else "All models are here and up to date.")
    return 0


def check(root: Path, lock: dict) -> int:
    now = state(root, lock)
    total = sum(map(len, now.values()))
    print(f"{len(now['ready'])} of {total} model files are ready ({lock['bundle']['tag']})")
    for kind, text in (
        ("missing", "missing (make models)"),
        ("old", "older version (make models)"),
        ("own", "changed on this computer (share it: make models-pack, then make models-publish)"),
    ):
        for n in now[kind]:
            print(f"  {n}: {text}")
    return 0 if len(now["ready"]) == total else 1


def pack(root: Path, lock: dict) -> int:
    found: dict[str, Path] = {}
    for pattern in TRAINED:
        hits = sorted(root.glob(pattern))
        if not hits:
            raise Problem(f"{pattern}: not found, so the bundle would not work. Train or download it first.")
        found |= {p.relative_to(root).as_posix(): p for p in hits}
    trained = {n: {"bytes": p.stat().st_size, "sha256": digest(p)} for n, p in sorted(found.items())}
    version = hashlib.sha256(json.dumps(trained, sort_keys=True).encode()).hexdigest()[:10]
    tag, file = f"models-{version}", f"ooty-models-{version}.zip"
    dest = root / BUNDLES / file
    if trained == lock.get("trained") and same(dest, lock["bundle"]):
        print(f"Nothing changed: still {tag}")
        return 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n, p in sorted(found.items()):
            info = zipfile.ZipInfo(n, (2026, 1, 1, 0, 0, 0))  # fixed date: the same files give the same bundle
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, p.read_bytes())
    tmp.replace(dest)
    changed = [n for n in trained if trained[n] != lock.get("trained", {}).get(n)]
    lock["trained"] = trained
    lock["bundle"] = {
        "file": file,
        "tag": tag,
        "url": f"https://github.com/{lock['repo']}/releases/download/{tag}/{file}",
        "bytes": dest.stat().st_size,
        "sha256": digest(dest),
    }
    write(root / LOCK, lock)
    print(f"{tag}: {len(trained)} files, {dest.stat().st_size / 1e6:.1f} MB, {len(changed)} new or changed")
    print(f"Next: make models-publish, then commit {LOCK}")
    return 0


def publish(root: Path, lock: dict) -> int:
    b, repo = lock["bundle"], lock["repo"]
    zipped = root / BUNDLES / b["file"]
    if not same(zipped, b):
        raise Problem("The bundle is not on this computer: run `make models-pack` first.")
    if shutil.which("gh") is None:
        raise Problem("The GitHub command line tool `gh` is needed: https://cli.github.com")
    seen = subprocess.run(
        ["gh", "release", "view", b["tag"], "-R", repo, "--json", "assets", "--jq", ".assets[].name"],
        capture_output=True, text=True,
    )  # fmt: skip
    if seen.returncode == 0 and b["file"] in seen.stdout.split():
        print(f"{b['tag']} is already published")
        return 0
    if seen.returncode == 0:
        done = subprocess.run(["gh", "release", "upload", b["tag"], str(zipped), "-R", repo])
    else:
        notes = "Trained model files. Install them from a clone with `make models`. Checksums: " + LOCK
        done = subprocess.run(
            ["gh", "release", "create", b["tag"], str(zipped), "-R", repo, "--title", b["tag"], "--notes", notes]
        )
    if done.returncode:
        raise Problem("GitHub did not accept the release (see the message above).")
    print(f"Published. Now commit {LOCK}, so that everyone gets this version.")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", nargs="?", default="get", choices=["get", "check", "pack", "publish"])
    ap.add_argument("--replace-mine", action="store_true", help="get: also replace files made on this computer")
    ap.add_argument("--root", type=Path, default=ROOT, help="repo root")
    a = ap.parse_args(argv)
    root = a.root.resolve()
    try:
        lock = read(root / LOCK)
        if not lock:
            raise Problem(f"{LOCK} is missing")
        if a.cmd == "get":
            return get(root, lock, a.replace_mine)
        return {"check": check, "pack": pack, "publish": publish}[a.cmd](root, lock)
    except Problem as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
