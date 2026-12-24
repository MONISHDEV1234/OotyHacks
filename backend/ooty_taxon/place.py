"""Family placement on top of the photo and sound heads.

The head's shares over its known classes are added up per family; the family is given when its total reaches
`family_at`, a cut chosen on validation answers (unfamiliar and ambiguous ones, known and unknown animals alike)
so that about `right_share` of the families given are right.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

RANKS = ("class", "order", "family", "genus")


def _sci(names: list) -> str:
    return next(
        (n for n in names if isinstance(n, str) and " " in n and "_" not in n), str(names[-1]).replace("_", " ")
    )


def class_names(root: Path) -> dict[str, dict[str, str]]:
    """modality -> class -> scientific name, from the photo and sound configs."""
    pc = yaml.safe_load((root / "backend/config/photo.yaml").read_text())
    ac = yaml.safe_load((root / "backend/config/audio.yaml").read_text())
    image = {k: _sci(v) for k, v in pc["known"].items()}
    image |= {k: str(v[1]) for k, v in {**pc["inat"]["known"], **pc["inat"]["also_on_traps"]}.items()}
    return {"image": image, "audio": {k: str(v[1]) for k, v in ac["known"].items()}}


def species_names(root: Path) -> dict[str, dict[str, str]]:
    """modality -> species key -> scientific name for every listed species (known and unknown), from the configs."""
    pc = yaml.safe_load((root / "backend/config/photo.yaml").read_text())
    ac = yaml.safe_load((root / "backend/config/audio.yaml").read_text())
    image = {k: _sci(v) for g in ("known", "val_unknown", "test_unknown") for k, v in pc[g].items()}
    for g in ("known", "also_on_traps", "val_unknown", "test_unknown"):
        image |= {k: str(v[1]) for k, v in pc["inat"].get(g, {}).items()}
    audio = {k: str(v[1]) for g in ("known", "val_unknown", "test_unknown") for k, v in ac[g].items()}
    return {"image": image, "audio": audio}


def taxa(cfg: dict, root: Path, names: set[str]) -> dict[str, dict]:
    """GBIF backbone class/order/family/genus per scientific name (cached in data/taxon/taxa.json)."""
    import requests  # only for lookups: the dashboard itself does not need it

    path = root / cfg["work"] / "taxa.json"
    have = json.loads(path.read_text()) if path.exists() else {}
    for n in sorted(names - set(have)):
        try:
            j = requests.get(cfg["match"], params={"name": n}, headers={"User-Agent": cfg["user_agent"]}, timeout=60)
            j = j.json()
        except (requests.RequestException, ValueError):
            continue
        have[n] = {r: (j.get(r) or "").lower() for r in RANKS}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(have, indent=1, sort_keys=True))
    return have


def family_shares(shares: np.ndarray, classes: list[str], family_of: dict[str, str]) -> tuple[np.ndarray, list[str]]:
    fams = sorted({family_of.get(c, "") for c in classes} - {""})
    m = np.zeros((len(classes), len(fams)), np.float32)
    for i, c in enumerate(classes):
        if family_of.get(c):
            m[i, fams.index(family_of[c])] = 1
    return shares @ m, fams


def placement(shares: np.ndarray, classes: list[str], family_of: dict[str, str], family_at: float) -> dict | None:
    """One answer: {family, family_p} or None when no family is sure enough."""
    f, fams = family_shares(shares[None, :], classes, family_of)
    i = int(np.argmax(f[0]))
    return {"family": fams[i], "family_p": round(float(f[0, i]), 4)} if f[0, i] >= family_at else None


METHODS = ("head", "network", "mix")


def answers(cfg: dict, root: Path, splits: tuple[str, ...]) -> pd.DataFrame:
    """Unfamiliar and ambiguous answers of some splits, with the family shares of each method."""
    from ooty_audio import run as arun
    from ooty_audio.embed import Perch, decode, windows
    from ooty_audio.head import Head as SoundHead
    from ooty_photo import run as prun
    from ooty_photo.head import Head as PhotoHead
    from ooty_taxon.zero import PhotoFamilies, SoundFamilies

    pc = yaml.safe_load((root / "backend/config/photo.yaml").read_text())
    ac = yaml.safe_load((root / "backend/config/audio.yaml").read_text())
    out = []
    m, x, _ = prun.load(pc, root)
    h = PhotoHead.load(root / pc["work"] / "head.npz")
    pa = m.p_animal.to_numpy()
    d, s = h.decide(x, pa), h.species(h.raw(x, pa))
    keep = (m.split.isin(splits) & m.role.isin(["known", "unknown"]) & ~m.extra).to_numpy()
    keep = keep & d.bucket.isin(["unfamiliar", "ambiguous"]).to_numpy()
    net = PhotoFamilies(root, cfg)
    zs = net(x[keep])
    for j, i in enumerate(np.flatnonzero(keep)):
        out.append(
            {
                "modality": "image",
                "truth": str(m.label.iat[i]),
                "role": m.role.iat[i],
                "species": m.species.iat[i],
                "shares": s[i],
                "classes": h.classes,
                "net": zs[j],
                "net_names": net.names,
            }
        )
    m, b = arun.load(ac, root)
    h = SoundHead.load(root / ac["work"] / "head.npz")
    d, s = h.decide(b), h.species(b)
    keep = (m.split.isin(splits) & m.group.isin(["known", "val_unknown", "test_unknown"])).to_numpy()
    keep = keep & d.bucket.isin(["unfamiliar", "ambiguous"]).to_numpy()
    perch, fam, e = Perch(ac, root), SoundFamilies(root, cfg), ac["encoder"]
    for i in np.flatnonzero(keep):
        r = m.iloc[i]
        try:
            y = decode(root / ac["data"] / r.local, e["rate"], e["seconds"] * e["most_windows"])
            w, _ = windows(y, e["rate"] * e["seconds"], e["most_windows"])
            zf = fam(perch(w, labels=True)["z"])
        except (ValueError, OSError):
            continue
        out.append(
            {
                "modality": "audio",
                "truth": str(r.label),
                "role": r.group,
                "species": r.species,
                "shares": s[i],
                "classes": h.classes,
                "net": zf,
                "net_names": fam.names,
            }
        )
    out = pd.DataFrame(out)
    sci = species_names(root)
    out["truth"] = [sci[m].get(k, t) for m, k, t in zip(out.modality, out.species, out.truth, strict=True)]
    out["new"] = ~out.role.eq("known")
    return out


def combine(method: str, shares, classes, family_of: dict, net, net_names: list[str]) -> tuple[str, float]:
    """The most likely family and its share, by one method: the head's classes, the network's own, or both."""
    h, hn = family_shares(np.asarray(shares, np.float32)[None, :], classes, family_of)
    if method == "head":
        i = int(np.argmax(h[0]))
        return hn[i], float(h[0, i])
    n = np.asarray(net, np.float32)
    if method == "mix":
        n = 0.5 * n
        for f, v in zip(hn, h[0], strict=True):
            if f in net_names:
                n[net_names.index(f)] += 0.5 * v
    i = int(np.argmax(n))
    return net_names[i], float(n[i])


def _families(cfg: dict, root: Path, a: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, dict[str, str]]]:
    names = class_names(root)
    tx = taxa(cfg, root, {n for v in names.values() for n in v.values()} | set(a.truth.str.lower()))
    family_of = {mod: {c: tx.get(n, {}).get("family", "") for c, n in v.items()} for mod, v in names.items()}
    a = a.assign(true_family=a.truth.str.lower().map(lambda n: tx.get(n, {}).get("family", "")))
    return a[a.true_family != ""].reset_index(drop=True), family_of


def _score(g: pd.DataFrame, method: str, at: float, family_of: dict) -> dict:
    got = [combine(method, r.shares, r.classes, family_of[r.modality], r.net, r.net_names) for r in g.itertuples()]
    fam, p = np.array([f for f, _ in got]), np.array([v for _, v in got])
    given, right = p >= at, fam == g.true_family.to_numpy()
    return {
        "files": len(g),
        "family_given": round(float(given.mean()), 4) if len(g) else 0.0,
        "right_when_given": round(float((right & given).sum() / max(given.sum(), 1)), 4),
    }


def fit(cfg: dict, root: Path) -> dict:
    """Per modality: the method and cut that give a family to the most new animals (val unknowns) while at least
    `right_share` of the families given are right, both for new animals and for known ones the head was unsure of."""
    a, family_of = _families(cfg, root, answers(cfg, root, ("val",)))
    chosen, report = {}, {}
    for mod, g in a.groupby("modality"):
        best, tried = None, []
        for method in METHODS:
            for at in cfg["try_family_at"]:
                new, old = _score(g[g.new], method, at, family_of), _score(g[~g.new], method, at, family_of)
                tried.append({"method": method, "family_at": at, "new": new, "known_unsure": old})
                ok = min(new["right_when_given"], old["right_when_given"]) >= cfg["right_share"]
                if ok and (best is None or new["family_given"] > best["new"]["family_given"]):
                    best = tried[-1]
        chosen[mod] = {"method": best["method"], "family_at": best["family_at"]} if best else None
        report[mod] = {"chosen": best, "tried": tried}
    (root / cfg["work"] / "family_at.json").write_text(json.dumps(chosen, indent=1))
    return report


def evaluate(cfg: dict, root: Path) -> dict:
    """The chosen method and cut on held-out files (photo final + test, sound test)."""
    cut = json.loads((root / cfg["work"] / "family_at.json").read_text())
    a, family_of = _families(cfg, root, answers(cfg, root, ("test", "final")))
    out = {}
    for mod, g in a.groupby("modality"):
        if not cut.get(mod):
            out[mod] = "no method passed on validation: no family given"
            continue
        c = cut[mod]
        out[mod] = {
            "rule": c,
            "new": _score(g[g.new], c["method"], c["family_at"], family_of),
            "known_unsure": _score(g[~g.new], c["method"], c["family_at"], family_of),
            "new_family_known_to_network": round(float(g[g.new].true_family.isin(set(g.net_names.iat[0])).mean()), 4),
        }
    return out


class Placer:
    """For the dashboard: family placement of one unfamiliar or ambiguous answer, as a TaxonomyPlacement."""

    SOURCE = {"image": "bioclip2", "audio": "perch2"}

    def __init__(self, root: Path, modality: str):
        cfg = yaml.safe_load((root / "backend/config/taxon.yaml").read_text())
        cut, tx = root / cfg["work"] / "family_at.json", root / cfg["work"] / "taxa.json"
        rule = json.loads(cut.read_text()).get(modality) if cut.exists() and tx.exists() else None
        self.modality, self.rule, self.net = modality, rule, None
        if rule:
            taxa_ = json.loads(tx.read_text())
            self.family_of = {c: taxa_.get(n, {}).get("family", "") for c, n in class_names(root)[modality].items()}
            if rule["method"] != "head":
                from ooty_taxon.zero import PhotoFamilies, SoundFamilies

                self.net = (PhotoFamilies if modality == "image" else SoundFamilies)(root, cfg)

    def __call__(self, shares: np.ndarray, classes: list[str], raw=None) -> dict | None:
        """`raw`: photo features (one row) or Perch label logits (rows: windows), for the network's own families."""
        if not self.rule or (self.net is not None and raw is None):
            return None
        net = (
            None if self.net is None else self.net(np.atleast_2d(raw))[0] if self.modality == "image" else self.net(raw)
        )
        names = self.net.names if self.net is not None else []
        fam, p = combine(self.rule["method"], shares, classes, self.family_of, net, names)
        if p < self.rule["family_at"]:
            return None
        return {"family": fam.capitalize(), "family_p": round(p, 4), "source": self.SOURCE[self.modality]}
