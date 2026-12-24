"""Discovery Dossier: template-only evidence report (backend/backendDocs/04 § 4).

Every value comes from stored, structured data. No text is generated here: the summary paragraph is the
explanation already stored for the item (a language model's or the template's), labelled with its source."""

from __future__ import annotations

import hashlib
import subprocess
import tempfile
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ooty_data.gold.assemble import band_for

TEMPLATES = Path(__file__).parent / "templates"
_env = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=select_autoescape(["html"]),
    trim_blocks=True,
    lstrip_blocks=True,
)
_env.filters["p2"] = lambda v: "–" if v is None else f"{v:.2f}"
_env.filters["band"] = lambda v: "–" if v is None else band_for(v)

LABELS = {
    "en": {
        "title": "Discovery dossier",
        "observation": "Observation",
        "cluster": "Unknown cluster",
        "probe": "Discovery probe",
        "where_when": "Where and when",
        "site": "Site",
        "recorded": "Recorded",
        "elevation": "Elevation (m)",
        "bucket": "Bucket",
        "reason": "Reason",
        "confidence": "Confidence",
        "band": "Band",
        "prediction_set": "Prediction set",
        "closest": "Closest known (not a match)",
        "candidates": "Candidates",
        "evidence": "Evidence",
        "audio": "Audio",
        "image": "Image",
        "modality_missing": "not recorded (weight 0)",
        "quality": "Quality",
        "weight": "Fusion weight",
        "taxonomy": "Deepest confident placement",
        "ecology": "Ecology check (flags; only a location far from every wild record changes an answer)",
        "plausibility": "Plausibility",
        "flags": "Flags",
        "none": "none",
        "references": "Nearest references",
        "similarity": "Similarity",
        "priority": "Priority breakdown",
        "summary": "Summary",
        "source_adaption": "Written with Adaption, checked against the data",
        "source_adaption_local": "Written offline by our Adaption-trained model, checked against the data",
        "source_local": "Written offline on this laptop, checked against the data",
        "source_template": "Template text from the data",
        "licences": "Licences of media shown",
        "size": "Members",
        "sites": "Sites",
        "nights": "Nights",
        "activity": "Activity by hour",
        "exemplars": "Exemplars",
        "positives": "Positive examples",
        "threshold": "Threshold",
        "val_auc": "Validation AUC",
        "detections": "Top detections",
        "score": "Score",
        "by_site": "Detections by site",
        "footer": "Built from stored pipeline data only. Simulated pairs and precomputed results are labelled as such.",
        "lang_fallback": "",
    },
    # Tamil labels come from D (frontend/frontendDocs i18n). Until then English labels are used and the page says so.
    "ta": {"lang_fallback": "Tamil labels pending; English shown."},
}


def labels(lang: str) -> dict:
    return {**LABELS["en"], **{k: v for k, v in LABELS.get(lang, {}).items() if v}}


def render_html(kind: str, ctx: dict, lang: str, base_href: str | None = None) -> str:
    return _env.get_template("dossier.html").render(kind=kind, L=labels(lang), lang=lang, base_href=base_href, **ctx)


class PdfUnavailable(RuntimeError):
    pass


def html_to_pdf(html: str, out: Path, chromium: str, timeout_s: float = 30.0) -> Path:
    """Headless Chromium print-to-PDF (A4 from the template's @page rule). Media load from base_href."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "dossier.html"
        src.write_text(html, encoding="utf-8")
        tmp = out.with_suffix(".part.pdf")
        cmd = [
            chromium,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-pdf-header-footer",
            f"--user-data-dir={td}/profile",
            "--run-all-compositor-stages-before-draw",
            "--virtual-time-budget=5000",
            f"--print-to-pdf={tmp}",
            src.as_uri(),
        ]
        try:
            subprocess.run(cmd, capture_output=True, timeout=timeout_s, check=False)
        except FileNotFoundError as e:
            raise PdfUnavailable(f"Chromium not found ({chromium}); set OOTY_CHROMIUM or print the HTML") from e
        except subprocess.TimeoutExpired as e:
            raise PdfUnavailable("PDF rendering timed out") from e
        if not tmp.exists() or tmp.stat().st_size < 500:
            raise PdfUnavailable("Chromium produced no PDF")
        tmp.replace(out)
    return out


def cache_key(*parts) -> str:
    return hashlib.sha1("|".join(map(str, parts)).encode(), usedforsecurity=False).hexdigest()[:20]
