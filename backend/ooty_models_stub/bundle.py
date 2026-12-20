"""World → assembler Bundle: renders mock media (or only computes URLs) and fills mock context."""

from __future__ import annotations

import copy
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from ooty_data.gold.assemble import Bundle
from ooty_data.gold.media import HOP, N_FFT, SPEC_META, SR, MediaWriter, stft
from ooty_data.gold.pulse import soundscape_indices
from ooty_models_stub.world import World, _sha, synth_audio, synth_image

ISO_DEMO_COUNT = 40


def band_mask(y: np.ndarray, f0: float, f1: float, t0: float, t1: float) -> np.ndarray:
    """A simple time-frequency mask on the STFT grid (stands in for the ML mask)."""
    frames = stft(y).shape[0]
    freqs = np.linspace(0, SR / 2, N_FFT // 2 + 1)
    times = np.arange(frames) * HOP / SR
    return ((freqs[None, :] >= f0) & (freqs[None, :] <= f1) & (times[:, None] >= t0) & (times[:, None] <= t1)).astype(
        np.float32
    )


def mock_data_health() -> dict:
    src = [
        (
            "animalclap",
            "AnimalCLAP audio (frogs, mammals, insects)",
            5200,
            None,
            0.0,
            41,
            12,
            23,
            4,
            "CC BY 4.0 (verify)",
            "good",
        ),
        ("insectset459", "InsectSet459", 2600, None, 0.0, 9, 0, 11, 2, "CC BY 4.0 (verify)", "good"),
        ("esc50", "ESC-50 environmental noise", 2000, None, 0.0, 0, 0, 0, 0, "CC BY-NC 3.0", "good"),
        ("wcs", "WCS camera traps (LILA)", 3100, None, 18.4, 212, 37, 61, 19, "CDLA-Permissive", "warning"),
        ("inat", "iNaturalist India photos (GBIF)", 1800, 1800, 6.1, 58, 21, 9, 3, "CC BY / CC BY-NC (mixed)", "good"),
        (
            "gbif",
            "GBIF occurrences, Nilgiris box",
            None,
            48210,
            22.7,
            1903,
            64,
            0,
            311,
            "CC BY 4.0 (cite DOI)",
            "warning",
        ),
        ("iucn", "IUCN Red List status", None, 15, 0.0, 0, 2, 0, 0, "IUCN terms (no redistribution)", "good"),
    ]
    return {
        "sources": [
            {
                "id": i,
                "name": n,
                "files": f or 0,
                **({"rows": rw} if rw is not None else {}),
                "missing_pct": mp,
                "duplicates_removed": d,
                "name_flags": nf,
                "label_issues": li,
                "quarantined": q,
                "licence": lic,
                "status": st,
            }
            for i, n, f, rw, mp, d, nf, li, q, lic, st in src
        ],
        "name_flags": [
            {
                "source_name": "Rana temporalis",
                "matched": "Indosylvirana temporalis",
                "match_type": "SYNONYM",
                "note": "accepted name used",
            },
            {
                "source_name": "Nilgiri tahr",
                "matched": "Nilgiritragus hylocrius",
                "match_type": "COMMON_NAME",
                "note": "mapped via reference table",
            },
            {
                "source_name": "Duttaphrynus melanosticus",
                "matched": "Duttaphrynus melanostictus",
                "match_type": "FUZZY_LOCAL",
                "note": "typo, needs review",
            },
        ],
        "adaption_quality": {"before": 61.0, "after": 84.0, "metric": "Adaptive Data quality score (mock)"},
    }


def world_bundle(w: World, media_dir: Path, render: bool = True, workers: int = 4) -> Bundle:
    writer = MediaWriter(Path(media_dir), dry=not render)
    media = copy.deepcopy(w.media)

    def do(m):
        key = f"{w.seed}|{m['media_id']}"
        if m["modality"] == "audio":
            y = synth_audio(m["synth"]) if render else np.zeros(int(m["duration_s"] * SR), dtype=np.float32)
            m["spectrogram_url"] = writer.spectrogram(m["media_id"], y, key)
            writer.mini_spectrogram(m["media_id"], y, key)
            m["clip_url"] = writer.clip(m["media_id"], y, key)
            m["spec_meta"] = SPEC_META
        else:
            img = synth_image(m["synth"]) if render else None
            if render:
                m["url"], m["thumb_url"] = writer.image(m["media_id"], img, key)
            else:
                m["url"] = writer._out("img", m["media_id"], key, "jpg")[1]
                m["thumb_url"] = writer._out("thumb", m["media_id"], key, "webp")[1]
        m.pop("synth", None)
        return m

    with ThreadPoolExecutor(max_workers=workers if render else 1) as ex:
        media = list(ex.map(do, media))

    soundscapes = copy.deepcopy(w.soundscapes)
    for s in soundscapes:
        y = synth_audio(s["synth"]) if render else np.zeros(int(s["duration_s"] * SR), dtype=np.float32)
        key = f"{w.seed}|{s['soundscape_media_id']}"
        s["tiles"] = writer.tiles(s["soundscape_media_id"], y, key)
        s["clip_url"] = writer.clip(s["soundscape_media_id"], y, key)
        s["spec_meta"] = SPEC_META
        s["indices"] = soundscape_indices(y if render else synth_audio(s["synth"]))
        s.pop("synth", None)

    # isolated audio for the first demo observations with a call region
    by_media = {m["media_id"]: m for m in w.media}
    iso = {}
    for reg in w.regions[:ISO_DEMO_COUNT]:
        if not reg.get("obs_id"):
            continue
        src = by_media[reg["obs_media"]]
        key = f"{w.seed}|{src['media_id']}"
        if render:
            y = synth_audio(src["synth"])
            iso[reg["obs_id"]] = writer.isolated(
                reg["obs_id"], y, band_mask(y, reg["f0"], reg["f1"], reg["t0"], reg["t1"]), key
            )
        else:
            iso[reg["obs_id"]] = writer._out("iso", reg["obs_id"], key + "|iso", "ogg")[1]

    # mock nearby GBIF records: plenty inside the species' elevation range, rare outside
    nearby = {}
    for s in w.species:
        lo, hi = s["elev_range"]
        for st in w.sites:
            r = random.Random(_sha("nearby", s["key"], st["id"]))
            inside = lo <= st["elevation_m"] <= hi
            nearby[(s["key"], st["id"])] = r.randrange(3, 40) if inside else r.choice([0, 0, 1, 2])

    return Bundle(
        species=w.species,
        sites=w.sites,
        media=media,
        results=w.results,
        boxes=w.boxes,
        regions=w.regions,
        clusters=w.clusters,
        map_points=w.map_points,
        anchors=w.anchors,
        soundscapes=soundscapes,
        soundscape_detections=w.soundscape_detections,
        references=w.references,
        metrics=w.metrics,
        data_health=mock_data_health(),
        nearby_records=nearby,
        iso_urls=iso,
    )
