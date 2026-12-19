"""CLI entrypoint for Beyond the Canopy ML pipeline (ooty_ml)."""

from __future__ import annotations

import argparse
import json
from typing import Sequence

from ooty_ml.config import load_ml_config
from ooty_ml.t0_t1 import run_t0, run_t1
from ooty_ml.t2_embed import run_post_t2_cosine_dedup, run_t2_audio, run_t2_images


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ooty_ml", description="Beyond the Canopy ML pipeline")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("t0", help="Load each frozen encoder once and verify peak VRAM < 7 GB")
    sub.add_parser("t1", help="Verify frozen split hash and silver invariants")
    sub.add_parser("t2-images", help="Extract MegaDetectorV6 + BioCLIP 2 embeddings & image quality")
    sub.add_parser("t2-audio", help="Extract Perch 2.0 + AnimalCLAP + BioLingual embeddings & audio quality")
    sub.add_parser("t2-dedup", help="Post-T2 cross-split embedding cosine > 0.98 dedup")
    sub.add_parser("t2", help="Run full T2 (images + audio + cosine dedup)")

    args = parser.parse_args(list(argv) if argv is not None else None)
    cfg = load_ml_config()

    if args.cmd == "t0":
        res = run_t0(cfg)
        print(json.dumps(res, indent=2))
        return 0
    if args.cmd == "t1":
        res = run_t1(cfg)
        print(json.dumps(res, indent=2))
        return 0
    if args.cmd == "t2-images":
        res = run_t2_images(cfg)
        print(json.dumps(res, indent=2))
        return 0
    if args.cmd == "t2-audio":
        res = run_t2_audio(cfg)
        print(json.dumps(res, indent=2))
        return 0
    if args.cmd == "t2-dedup":
        res = run_post_t2_cosine_dedup(cfg)
        print(json.dumps(res, indent=2))
        return 0
    if args.cmd == "t2":
        r_img = run_t2_images(cfg)
        r_aud = run_t2_audio(cfg)
        r_ded = run_post_t2_cosine_dedup(cfg)
        print(json.dumps({"images": r_img, "audio": r_aud, "dedup": r_ded}, indent=2))
        return 0
    return 1
