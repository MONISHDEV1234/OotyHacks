"""Clean tables → arrays for the model, aligned by site × species × period.

Audio and camera surveys meet here: each keeps its own detection and false-alarm effects.
Scaling values are learned once (`Scaler`) and reused, so a saved model reads new data the same way.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ooty_ghost.clean import Tables

CONDITIONS = ["noise_index", "obstruction_index", "rain_index"]
HABITAT = ["canopy_fraction", "fragmentation", "disturbance_index", "water_availability"]


@dataclass
class Scaler:
    stats: dict[str, tuple[float, float]] = field(default_factory=dict)
    frozen: bool = False

    def __call__(self, name: str, x) -> np.ndarray:
        x = np.asarray(x, dtype=float)
        if name not in self.stats:
            if self.frozen:
                raise KeyError(f"no saved scaling for {name}")
            sd = float(np.nanstd(x))
            self.stats[name] = (float(np.nanmean(x)), sd if sd > 0 else 1.0)
        m, s = self.stats[name]
        return np.nan_to_num((x - m) / s)  # unknown → average conditions


@dataclass
class Design:
    sites: list[str]
    species: list[str]
    waves: list[str]
    region: np.ndarray  # per site
    detected: np.ndarray  # one entry per usable survey × species
    score: np.ndarray
    cell: np.ndarray  # (site · species) · period index
    x_det: np.ndarray
    x_false: np.ndarray
    x_first: np.ndarray  # site·species × features: present in the first period
    x_move: np.ndarray  # site·species × (periods − 1) × features: colonisation and loss
    names: dict[str, list[str]]
    kind: dict[str, list[str]]  # prior group per column
    labels: np.ndarray  # site·species × periods: 1, 0, or −1 when unknown
    surveys_used: np.ndarray  # per cell
    detections: np.ndarray  # per cell

    @property
    def n_series(self) -> int:
        return len(self.sites) * len(self.species)

    def series_site(self) -> np.ndarray:
        return np.repeat(np.arange(len(self.sites)), len(self.species))


def _by_species(x: np.ndarray, names: list[str], n_species: int) -> tuple[np.ndarray, list[str], list[str]]:
    """Shared effects plus a small per-species correction for each of them."""
    k = np.tile(np.arange(n_species), len(x) // n_species)
    onehot = np.eye(n_species)[k]
    cols, out_names, kinds = [x], list(names), ["free" if n == "level" else "slope" for n in names]
    for j, n in enumerate(names):
        cols.append(x[..., j : j + 1] * onehot.reshape(len(x), *([1] * (x.ndim - 2)), n_species))
        out_names += [f"{n}|species{i}" for i in range(n_species)]
        kinds += ["species_level" if n == "level" else "species_slope"] * n_species
    return np.concatenate(cols, axis=-1), out_names, kinds


def build(t: Tables, cfg: dict, scale: Scaler) -> Design:
    m = cfg["model"]
    sites, species, waves = sorted(t.sites.site_id), sorted(t.species.species_id), t.waves
    si = t.sites.set_index("site_id").loc[sites]
    ns, nk, nt = len(sites), len(species), len(waves)
    pos = {n: {v: i for i, v in enumerate(vs)} for n, vs in (("site", sites), ("species", species), ("wave", waves))}

    # ---------------------------------------------------------------- one row per survey × species
    o = t.detector_outputs[t.detector_outputs.detected.notna()].merge(t.surveys, on="survey_id")
    o = o.merge(t.species, on="species_id")
    k = o.species_id.map(pos["species"]).to_numpy()
    cell = (o.site_id.map(pos["site"]).to_numpy() * nk + k) * nt + o.wave.map(pos["wave"]).to_numpy()
    modes = {"audio": (o.modality == "AUDIO").to_numpy(float), "camera": (o.modality == "CAMERA").to_numpy(float)}
    new_fw = (o.firmware == "F2").to_numpy(float)
    effort = np.log1p(100 * o.active_minutes / o.scheduled_minutes)
    det: dict[str, tuple[np.ndarray, str]] = {}
    fal: dict[str, tuple[np.ndarray, str]] = {}
    for name, on in modes.items():
        det[f"{name}:level"] = (on, "free")
        det[f"{name}:new_firmware"] = (on * new_fw, "slope")
        det[f"{name}:suitability"] = (on * scale(f"{name}_suit", o[f"{name}_suitability"]), "slope")
        fal[f"{name}:level"] = (on, "free")
        fal[f"{name}:new_firmware"] = (on * new_fw, "free")
        for c in CONDITIONS:
            v = on * scale(c, o[c])
            det[f"{name}:{c}"] = (v, "slope")
            if m["false_alarm_conditions"]:
                fal[f"{name}:{c}"] = (v, "slope")
        det[f"{name}:effort"] = (on * scale(f"{name}_effort", effort.where(on > 0)), "slope")
        for g in ("DAWN", "DAY", "NIGHT"):
            for guild in sorted(t.species.guild.unique()):
                hit = on * ((o.time_of_day == g) & (o.guild == guild)).to_numpy(float)
                det[f"{name}:{g}:{guild}"] = (hit, "slope")
        for i in range(nk):
            det[f"{name}:species{i}"] = (on * (k == i), "species_detection")

    # ---------------------------------------------------------------- one row per site × species (× period)
    hab = t.habitat_by_wave.set_index(["site_id", "wave"]).reindex(pd.MultiIndex.from_product([sites, waves]))[HABITAT]
    hab = hab.groupby(level=0, sort=False).transform(lambda s: s.interpolate(limit_direction="both"))
    h = np.stack([scale(c, hab[c]) for c in HABITAT], -1).reshape(ns, nt, -1)
    elev = scale("elevation_m", si.elevation_m)
    fixed = np.stack([elev, elev**2 - 1, scale("isolation", si.initial_isolation)], -1)
    fixed_names = ["elevation", "elevation_squared", "isolation"]
    first = np.concatenate([np.ones((ns, 1)), h[:, 0], fixed], -1)
    move = [np.ones((ns, nt - 1, 1)), h[:, 1:], np.repeat(fixed[:, None], nt - 1, 1)]
    move_names = ["level", *HABITAT, *fixed_names]
    if m["habitat_change"]:
        move.append(h[:, 1:] - h[:, :-1])
        move_names += [f"change:{c}" for c in HABITAT]
    move = np.concatenate(move, -1)
    x_first, n_first, k_first = _by_species(np.repeat(first, nk, 0), ["level", *HABITAT, *fixed_names], nk)
    x_move, n_move, k_move = _by_species(np.repeat(move, nk, 0), move_names, nk)
    if m["period_effects"]:
        per = np.repeat(np.eye(nt - 1)[None], ns * nk, 0)
        x_move = np.concatenate([x_move, per], -1)
        n_move, k_move = [*n_move, *(f"period:{w}" for w in waves[1:])], [*k_move, *(["slope"] * (nt - 1))]

    labels = np.full(ns * nk * nt, -1)
    r = t.reference_occupancy[t.reference_occupancy.occupied.notna()]
    if len(r):
        at = (r.site_id.map(pos["site"]) * nk + r.species_id.map(pos["species"])) * nt + r.wave.map(pos["wave"])
        labels[at.to_numpy(int)] = r.occupied.to_numpy(int)
    y = o.detected.to_numpy(float)
    n_cells = ns * nk * nt
    return Design(
        sites=sites,
        species=species,
        waves=waves,
        region=si.region.to_numpy(str),
        detected=y,
        score=o.model_score.to_numpy(float) if m["use_scores"] else np.full(len(o), np.nan),
        cell=cell,
        x_det=np.stack([v for v, _ in det.values()], -1),
        x_false=np.stack([v for v, _ in fal.values()], -1),
        x_first=x_first,
        x_move=x_move,
        names={"det": list(det), "false": list(fal), "first": n_first, "move": n_move},
        kind={
            "det": [g for _, g in det.values()],
            "false": [g for _, g in fal.values()],
            "first": k_first,
            "move": k_move,
        },
        labels=labels.reshape(-1, nt),
        surveys_used=np.bincount(cell, minlength=n_cells).reshape(-1, nt),
        detections=np.bincount(cell, y, minlength=n_cells).reshape(-1, nt).astype(int),
    )
