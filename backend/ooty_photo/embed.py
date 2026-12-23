"""Photo → animal crop (MegaDetector v6) → 768 numbers (BioCLIP 2). Both networks stay frozen."""

from __future__ import annotations

import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageFile

ImageFile.LOAD_TRUNCATED_IMAGES = True
ANIMAL, PERSON = 0, 1


def open_photo(path: Path, side: int = 1600) -> Image.Image:
    """Large JPEGs are decoded at half size or less (never below `side`): much faster, and more than the models use."""
    img = Image.open(path)
    if img.format == "JPEG":
        img.draft("RGB", (side, side))
    return img.convert("RGB")


def device() -> str:
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


class Detector:
    """MegaDetector v6: the best animal box (as fractions of the photo) and the highest animal and person scores."""

    columns = ("p_animal", "p_person", "animals", "x0", "y0", "x1", "y1")

    def __init__(self, cfg: dict, root: Path):
        os.environ.setdefault("YOLO_OFFLINE", "true")
        from ultralytics import YOLO, settings

        if settings.get("sync"):
            settings.update({"sync": False})  # no usage reports: the module works offline and sends nothing
        self.d = cfg["detector"]
        self.net = YOLO(root / cfg["models"] / self.d["weights"])

    def __call__(self, img: Image.Image) -> tuple:
        """One photo at a time: the large detector does not fit a 4 GB card with more."""
        gpu = device()
        r = self.net.predict(
            img, imgsz=self.d["image_size"], conf=self.d["floor"], device=gpu, verbose=False, half=gpu == "cuda"
        )[0]
        cls, conf = r.boxes.cls.cpu().numpy().astype(int), r.boxes.conf.cpu().numpy()
        a = np.flatnonzero(cls == ANIMAL)
        best = a[np.argmax(conf[a])] if len(a) else None
        box = r.boxes.xyxyn.cpu().numpy()[best] if best is not None else [np.nan] * 4
        person = float(conf[cls == PERSON].max(initial=0.0))
        return (float(conf[best]) if best is not None else 0.0, person, int((conf[a] > 0.3).sum()), *map(float, box))


def crop(img: Image.Image, box, margin: float) -> Image.Image:
    """Square crop around the box with a little context; the whole photo when there is no box."""
    if box is None or not np.all(np.isfinite(box)):
        return img
    w, h = img.size
    x0, y0, x1, y1 = box[0] * w, box[1] * h, box[2] * w, box[3] * h
    side = max(x1 - x0, y1 - y0) * (1 + 2 * margin)
    side = max(side, 32.0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    left, top = (min(max(c - side / 2, 0), max(full - side, 0)) for c, full in ((cx, w), (cy, h)))
    return img.crop((int(left), int(top), int(min(left + side, w)), int(min(top + side, h))))


class Encoder:
    def __init__(self, cfg: dict, root: Path):
        import open_clip
        import torch

        self.torch, self.device = torch, device()
        ref = f"local-dir:{root / cfg['models'] / 'bioclip2'}"
        self.net, _, self.pre = open_clip.create_model_and_transforms(ref)
        self.net = self.net.to(self.device).eval()
        if self.device == "cuda":
            self.net = self.net.half()
        self.tokens = open_clip.get_tokenizer("ViT-L-14")

    def _unit(self, x) -> np.ndarray:
        return self.torch.nn.functional.normalize(x.float(), dim=-1).cpu().numpy()

    def images(self, pictures: list[Image.Image], pool: ThreadPoolExecutor, batch: int = 32) -> np.ndarray:
        ready = list(pool.map(self.pre, pictures))
        out = []
        with self.torch.inference_mode():
            for i in range(0, len(ready), batch):
                x = self.torch.stack(ready[i : i + batch]).to(self.device)
                out.append(self._unit(self.net.encode_image(x.half() if self.device == "cuda" else x)))
        return np.concatenate(out)

    def texts(self, names: list[str]) -> np.ndarray:
        with self.torch.inference_mode():
            return self._unit(self.net.encode_text(self.tokens(names).to(self.device)))


class Reader:
    """Photo files → detector results and two views of each animal: the tight crop, and the average with a wider one."""

    def __init__(self, cfg: dict, root: Path):
        self.margins = cfg["crop_margins"]
        self.detect, self.encode, self.pool = Detector(cfg, root), Encoder(cfg, root), ThreadPoolExecutor(8)

    def __call__(self, paths: list[Path]) -> tuple[pd.DataFrame, np.ndarray]:
        photos = list(self.pool.map(open_photo, paths))
        d = pd.DataFrame([self.detect(p) for p in photos], columns=Detector.columns)
        boxes = d[["x0", "y0", "x1", "y1"]].to_numpy()
        views = [crop(p, b, m) for m in self.margins for p, b in zip(photos, boxes, strict=True)]
        return d, self.encode.images(views, self.pool).reshape(len(self.margins), len(paths), -1).transpose(1, 0, 2)


def animal_features(views: np.ndarray) -> np.ndarray:
    x = views.mean(1)
    return x / np.linalg.norm(x, axis=1, keepdims=True)


MANIFESTS = (
    "manifest.parquet",
    "manifest_more.parquet",
    "manifest_inat.parquet",
    "manifest_world.parquet",
    "manifest_bulk.parquet",
    "manifest_bulk2.parquet",
    "manifest_inat_more.parquet",
)


def photos(cfg: dict, root: Path) -> pd.DataFrame:
    """Every downloaded photo of every manifest, one row each."""
    frames = []
    for name in MANIFESTS:
        if (path := root / cfg["work"] / name).exists():
            m = pd.read_parquet(path)
            frames.append(m.assign(manifest=name))
    m = pd.concat(frames, ignore_index=True)
    m["extra"] = m.extra.eq(True) if "extra" in m else False
    m["visit"] = m["visit"].fillna(m.id) if "visit" in m else m.id
    return m[m.error.isna()].reset_index(drop=True)


def run(cfg: dict, root: Path, group: int = 32) -> pd.DataFrame:
    """Read every photo once. Finished groups are kept, so a stopped run goes on where it was."""
    m = photos(cfg, root)
    settings = json.dumps([cfg["detector"]["weights"], cfg["detector"]["image_size"], cfg["crop_margins"]])
    parts = root / cfg["work"] / f"parts-{hashlib.sha256(settings.encode()).hexdigest()[:8]}"
    parts.mkdir(parents=True, exist_ok=True)
    done = {k for p in parts.glob("*.parquet") for k in pd.read_parquet(p, columns=["local"]).local}
    todo = [k for k in m.local if k not in done]
    if todo:
        read = Reader(cfg, root)
    for i in range(0, len(todo), group):
        names = todo[i : i + group]
        d, views = read([root / cfg["data"] / "images" / k for k in names])
        d = d.assign(local=names, views=list(views.astype(np.float16).reshape(len(names), -1)))
        key = hashlib.sha256("|".join(names).encode()).hexdigest()[:16]
        d.to_parquet(parts / f"{key}.part")
        os.replace(parts / f"{key}.part", parts / f"{key}.parquet")
    d = pd.concat([pd.read_parquet(p) for p in sorted(parts.glob("*.parquet"))]).drop_duplicates("local")
    m = m.merge(d, on="local", how="inner", validate="one_to_one")
    views = np.stack(m.pop("views")).reshape(len(m), len(cfg["crop_margins"]), -1).astype(np.float32)
    np.savez(root / cfg["work"] / "embeddings.npz", views=views)
    m.to_parquet(root / cfg["work"] / "photos.parquet")
    return m
