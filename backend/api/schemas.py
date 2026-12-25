"""The data contract (Pydantic v2).

Mirrored by frontend/web/src/lib/types.ts: change both together.
"""

from __future__ import annotations

import math
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CONTRACT_VERSION = "1.0.0"

Prob = Annotated[float, Field(ge=0.0, le=1.0)]
Score100 = Annotated[float, Field(ge=0.0, le=100.0)]

Bucket = Literal["known", "unfamiliar", "ambiguous", "noise"]
Modality = Literal["audio", "image", "tabular"]
Band = Literal["high", "medium", "low"]
Iucn = Literal["CR", "EN", "VU", "NT", "LC", "DD", "NE"]
InboxStatus = Literal["new", "investigating", "confirmed_known", "candidate_new", "artefact"]
Reason = Literal["novel", "conflict", "low_margin", "high_uncertainty", "low_quality", "noise", "confident"]
Stage = Literal[
    "received",
    "quality",
    "noise_gate",
    "embeddings",
    "open_set",
    "fusion",
    "ecology",
    "taxonomy",
    "explanation",
    "done",
]
STAGES: tuple[str, ...] = Stage.__args__  # type: ignore[attr-defined]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


# ---------------------------------------------------------------- core types
class Species(Model):
    key: str
    common: str
    scientific: str
    gbif_key: int | None = None
    iucn: Iucn | None = None


class SpeciesScore(Model):
    species: Species
    p: Prob


class ModalityOpinion(Model):
    present: bool
    quality: Prob
    energy_norm: Prob
    weight: Prob
    evidence: dict[str, Annotated[float, Field(ge=0.0)]]
    novelty: Prob
    p_noise: Prob
    top: list[SpeciesScore]
    prediction_set: list[str] | None = None


class SpecMeta(Model):
    px_per_s: int = 100
    height_px: int = 256
    f_min: float = 50.0
    f_max: float = 16000.0
    scale: Literal["mel_htk"] = "mel_htk"
    colormap: Literal["magma"] = "magma"


class AudioRegion(Model):
    t0: float
    t1: float
    f0: float
    f1: float
    label: str
    score: Prob


class AudioEvidence(ModalityOpinion):
    clip_url: str
    isolated_url: str | None = None
    spectrogram_url: str
    attribution_url: str | None = None
    spec_meta: SpecMeta
    duration_s: float
    sample_rate: int
    snr_db: float
    rain_energy: Prob
    wind_energy: Prob
    regions: list[AudioRegion]


class Box(Model):
    x: float
    y: float
    w: float
    h: float
    label: str
    score: Prob


class QualityDetail(Model):
    blur: Prob
    brightness: Prob
    ir: bool
    occlusion: Prob


class ImageEvidence(ModalityOpinion):
    url: str
    thumb_url: str
    heatmap_url: str | None = None
    width: int
    height: int
    boxes: list[Box]
    quality_detail: QualityDetail


class ClosestKnown(Model):
    species: Species
    similarity: Prob


class Fusion(Model):
    bucket: Bucket
    reason: Reason
    top: list[SpeciesScore]
    prediction_set: list[str] | None = None
    weights: dict[Modality, Prob]
    conflict: Prob
    uncertainty: Prob
    novelty: Prob
    closest_known: ClosestKnown | None = None
    would_resolve: list[Literal["longer_recording", "clearer_photo", "second_modality"]] | None = None
    co_occurrence_hint: bool | None = None


class Ecology(Model):
    plausibility: Prob
    elevation_m: float
    species_elev_range_m: tuple[float, float] | None = None
    month_prior: Prob | None = None
    nearby_records: int
    flags: list[Literal["range_anomaly", "season_anomaly", "never_recorded_here"]]


class Trait(Model):
    value: str
    p: Prob


class TaxonomyPlacement(Model):
    family: str | None = None
    family_p: Prob | None = None
    # the most exact name the evidence supports, for animals our own models were not trained on (ooty_wide)
    rank: Literal["species", "genus", "family", "order", "class"] | None = None
    name: str | None = None
    name_p: Prob | None = None
    common: str | None = None
    order: str | None = None
    animal_class: str | None = None
    genus: str | None = None
    genus_p: Prob | None = None
    source: Literal["animalclap", "biolingual", "bioclip2", "bioclip2.5", "perch2"]
    traits: dict[str, Trait] | None = None


class PriorityBreakdown(Model):
    score: Score100
    novelty: Prob
    recurrence: Prob
    ecological_anomaly: Prob
    signal_clarity: Prob
    cross_modal_support: Prob
    iucn_weight: Prob


class EvidenceRef(Model):
    kind: Literal["audio_region", "image_box", "record", "reference", "metric"]
    ref: str
    label: str


class Explanation(Model):
    en: str
    ta: str | None = None
    evidence: list[EvidenceRef]
    source: Literal["adaption", "adaption_local", "local", "template"]


class Reference(Model):
    kind: Literal["audio", "image"]
    species: Species
    url: str
    thumb_url: str | None = None
    similarity: Prob


class Review(Model):
    status: InboxStatus
    note: str | None = None
    by: str | None = None
    at: str | None = None


class Observation(Model):
    id: str
    site_id: str
    lat: float
    lon: float
    elevation_m: float
    location_blur_m: float | None = None  # the published position is hidden on purpose: only true to this many metres
    recorded_at: str
    audio: AudioEvidence | None = None
    image: ImageEvidence | None = None
    tabular: ModalityOpinion | None = None
    fusion: Fusion
    ecology: Ecology
    taxonomy_placement: TaxonomyPlacement | None = None
    cluster_id: str | None = None
    priority: PriorityBreakdown | None = None
    explanation: Explanation
    references: list[Reference]
    review: Review | None = None


class ModalityPresence(Model):
    present: bool
    weight: Prob


class ObservationSummary(Model):
    id: str
    site_id: str
    recorded_at: str
    elevation_m: float
    location_blur_m: float | None = None
    bucket: Bucket
    headline_species: Species | None = None
    p: Prob | None = None
    band: Band | None = None
    modalities: dict[Modality, ModalityPresence]
    conflict: Prob
    thumb_url: str | None = None
    mini_spec_url: str | None = None
    priority: Score100 | None = None

    @field_validator("headline_species")
    @classmethod
    def _no_forced_name(cls, v: Species | None, info):
        if v is not None and info.data.get("bucket") in ("unfamiliar", "ambiguous"):
            raise ValueError("headline_species must be null for unfamiliar and ambiguous items")
        return v


class Cluster(Model):
    id: str
    size: int
    sites: list[str]
    nights: int
    recurrence: list[int]
    bio_purity: Prob
    artefact_p: Prob
    centroid: tuple[float, float]
    taxonomy_placement: TaxonomyPlacement | None = None
    exemplars: list[ObservationSummary]
    hour_histogram: list[int] = Field(min_length=24, max_length=24)
    priority: PriorityBreakdown
    status: InboxStatus


class ClusterDetail(Cluster):
    members: list[ObservationSummary]


class InboxItem(Model):
    id: str
    kind: Literal["observation", "cluster"]
    ref_id: str
    rank: int
    priority: PriorityBreakdown
    status: InboxStatus
    note: str | None = None
    title: str
    thumb_url: str | None = None
    why: str


class Anchor(Model):
    species: Species
    x: float
    y: float


class MapPoints(Model):
    id: list[str]
    x: list[float]
    y: list[float]
    bucket: list[Bucket]
    cluster: list[str | None]
    site: list[str]
    hour: list[int]
    anchors: list[Anchor]


class Tile(Model):
    t0: float
    t1: float
    url: str


class SoundscapeDetection(Model):
    t0: float
    t1: float
    f0: float | None = None
    f1: float | None = None
    species: Species | None = None
    bucket: Bucket
    p: Prob
    obs_id: str | None = None


class Soundscape(Model):
    id: str
    site_id: str
    start: str
    duration_s: float
    tiles: list[Tile]
    spec_meta: SpecMeta
    clip_url: str
    detections: list[SoundscapeDetection]


# ---------------------------------------------------------------- overview, trends, health, metrics
class Site(Model):
    id: str
    name: str
    lat: float
    lon: float
    elevation_m: float
    count: int


class Intake(Model):
    status: Literal["waiting", "running", "done", "failed"]
    stage: str | None = None
    started_at: str | None = None


class Overview(Model):
    processed: int
    by_bucket: dict[Modality, dict[Bucket, int]]
    new_clusters: int
    top_priorities: list[InboxItem]
    data_health_score: Score100
    sites: list[Site]
    intake: Intake | None = None


class RichnessElevMonth(Model):
    elev_band: str
    month: int
    species: int


class ActivityHour(Model):
    hour: int
    count: int
    bucket: Bucket


class RichnessElev(Model):
    elev_m: float
    species: int


class WeatherPoint(Model):
    rain: float
    wind: float
    detections: int
    site_id: str
    date: str


class Trends(Model):
    richness_by_elev_month: list[RichnessElevMonth]
    activity_by_hour: list[ActivityHour]
    richness_by_elev: list[RichnessElev]
    weather_vs_detection: list[WeatherPoint]
    anomalies: list[ObservationSummary]
    iucn: dict[str, int]


class HealthSource(Model):
    id: str
    name: str
    files: int
    rows: int | None = None
    missing_pct: Annotated[float, Field(ge=0, le=100)]
    duplicates_removed: int
    name_flags: int
    label_issues: int
    quarantined: int
    licence: str
    status: Literal["good", "warning", "serious", "critical"]


class NameFlag(Model):
    source_name: str
    matched: str
    match_type: str
    note: str


class AdaptionQuality(Model):
    before: float
    after: float
    metric: str


class IntakeStage(Model):
    stage: str
    status: str
    seconds: float | None = None


class DataHealth(Model):
    sources: list[HealthSource]
    name_flags: list[NameFlag]
    adaption_quality: AdaptionQuality | None = None
    intake_stages: list[IntakeStage] | None = None


class Thresholds(Model):
    tau_noise: Prob
    tau_novel: Prob
    tau_conflict: Prob
    tau_uncertainty: Prob
    tau_margin: Prob


class KnownMetrics(Model):
    macro_f1: Prob
    top1: Prob
    cmap: Prob | None = None


class OpenSetMetrics(Model):
    auroc_near: Prob
    auroc_far: Prob
    fpr95: Prob
    oscr: Prob | None = None
    open_f1: Prob
    false_known_rate: Prob


class DiscoveryMetrics(Model):
    gcd_acc_all: Prob
    gcd_acc_old: Prob
    gcd_acc_new: Prob
    ami: Prob


class ReliabilityBin(Model):
    bin: int
    conf: Prob
    acc: Prob
    n: int


class CalibrationMetrics(Model):
    ece: Prob
    reliability: list[ReliabilityBin]


class RobustnessPoint(Model):
    snr_db: float
    open_f1: Prob
    known_f1: Prob


class Ablation(Model):
    name: str
    variant: str
    metric: str
    value: float


class ItemScore(Model):
    id: str
    novelty: Prob
    is_unknown: bool
    is_noise: bool
    p_noise: Prob
    sure: bool | None = None  # the model was sure enough to give a name, if the item is neither noise nor unfamiliar
    true_bucket: Bucket | None = None


class ModelScore(Model):
    key: str
    value: Prob
    low: Prob | None = None  # 95 % interval
    high: Prob | None = None
    n: int


class MadeBy(Model):
    """The run that wrote a model card's numbers (the `record` in the model's own metrics file)."""

    at: str
    git_commit: str | None
    git_dirty: bool | None = None  # tracked files differed from git_commit; None = not recorded
    config_sha256: str
    seed: int


class ModelCard(Model):
    """One trained model in its own final test. Numbers are copied from the model's own metrics file."""

    id: Literal["photo", "audio", "ghost"]
    scores: list[ModelScore]
    made_by: MadeBy | None = None


class Metrics(Model):
    models: list[ModelCard] | None = None
    known: KnownMetrics
    open_set: OpenSetMetrics
    discovery: DiscoveryMetrics
    calibration: CalibrationMetrics
    robustness: list[RobustnessPoint]
    ablations: list[Ablation]
    thresholds: Thresholds
    # `lambda` is a Python keyword: field is `lambda_`, serialised as "lambda"
    lambda_: float = Field(alias="lambda")
    item_scores: list[ItemScore]

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, populate_by_name=True, serialize_by_alias=True)


# ---------------------------------------------------------------- Ghost Population (backend/ooty_ghost)
class GhostTrend(Model):
    region: str
    species_id: str
    sites: int
    seen_change: float  # change in the share of sites where the species was detected, first to last period
    corrected_change: float  # change in the share of sites where it is likely present
    change_low: float
    change_high: float
    verdict: Literal["decline", "increase", "no_clear_change"]
    seen_trend_misleading: bool
    seen_by_period: list[Prob]
    corrected_by_period: list[Prob]


class GhostCheck(Model):
    species_id: str
    present_now_probability: Prob
    loss_probability: Prob


class GhostVisit(Model):
    site_id: str
    region: str
    cost: int
    value: float
    check_first: list[GhostCheck]


class GhostRegion(Model):
    region: str
    mean_site_value: float
    expected_losses_unlabelled_sites: float


class GhostScore(Model):
    """Tested on labelled sites that were left out of the fit."""

    labels: int
    labelled_sites: int
    accuracy: Prob
    accuracy_low: Prob
    accuracy_high: Prob
    best_simple_rule: Prob
    real_losses: int
    losses_found: Prob
    losses_correct: Prob


class GhostReport(Model):
    species: dict[str, str]  # id → guild
    periods: list[str]
    score: GhostScore
    site_changes: dict[str, int]  # what happened at unlabelled sites where a species stopped being detected
    misleading_trends: int
    trends: list[GhostTrend]
    budget: int
    spent: int
    visits: list[GhostVisit]
    regions: list[GhostRegion]
    data_fixes: dict[str, int]
    made_at: str


# ---------------------------------------------------------------- live analysis and jobs
class AnalyzeEvent(Model):
    job: str
    stage: Stage
    status: Literal["started", "done", "error"]
    ms: int | None = None
    detail: str | None = None
    observation_id: str | None = None


JobKind = Literal["analyze", "robustness", "discovery", "discovery_register", "retrain", "warmup"]
JobStatus = Literal["queued", "running", "done", "error", "cancelled", "timeout"]


class Job(Model):
    job: str
    kind: JobKind
    status: JobStatus
    position: int | None = None
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None
    result_ref: str | None = None


class JobAccepted(Model):
    job: str
    position: int | None = None
    probe_id: str | None = None


class WriterStatus(Model):
    ready: bool
    model: str
    detail: str


class Health(Model):
    ok: bool
    mode: Literal["live", "snapshot"]
    store: Literal["fixtures", "gold"]
    models_ready: bool
    models: Literal["stub", "real"]
    gold_version: str
    ml_export: str
    queue_length: int
    gpu_worker: Literal["idle", "busy", "stuck", "stopped"]
    gpu: dict[str, int] | None = None
    writer: WriterStatus | None = None
    contract_version: str = CONTRACT_VERSION


# ---------------------------------------------------------------- writes
class InboxPatch(Model):
    status: InboxStatus | None = None
    note: Annotated[str, Field(max_length=2000)] | None = None
    by: Annotated[str, Field(max_length=80)] | None = None


class ManualInboxCreate(Model):
    title: Annotated[str, Field(min_length=1, max_length=120)]
    note: Annotated[str, Field(max_length=2000)] | None = None
    obs_ids: Annotated[list[str], Field(min_length=1, max_length=5000)]


class FeedbackIn(Model):
    obs_id: str
    action: Literal["confirm", "relabel", "noise"]
    species_key: str | None = None


class FeedbackOut(Model):
    accepted: bool
    retrain_job: str | None = None


# ---------------------------------------------------------------- strategy features
class Probe(Model):
    probe_id: str
    name: str
    positives: list[str]
    negatives: list[str]
    threshold: float | None = None
    val_auc: Prob | None = None


class ProbeCreate(Model):
    name: Annotated[str, Field(min_length=1, max_length=80)]
    positive_ids: Annotated[list[str], Field(min_length=3, max_length=50)]
    negative_ids: Annotated[list[str], Field(max_length=200)] = []


class ProbeDetection(Model):
    obs: ObservationSummary
    score: Prob


class SiteCount(Model):
    site_id: str
    count: int


class DayCount(Model):
    date: str
    count: int


class ProbeDetail(Model):
    probe: Probe
    status: JobStatus
    detections: list[ProbeDetection]
    by_site: list[SiteCount]
    by_day: list[DayCount]


class Registered(Model):
    species_key: str


class RobustnessRequest(Model):
    obs_id: str
    snr_db: Literal[20, 10, 5, 0] | None = None
    noise_kind: Literal["rain", "wind"] = "rain"
    blur_sigma: Literal[0, 1, 2, 4] | None = None
    drop: list[Modality] = []
    remove_location: bool = False


class RobustnessResult(Model):
    baseline: Observation
    observation: Observation
    cached: bool


class AnthrophonyAlert(Model):
    at: str
    kind: Literal["chainsaw", "engine", "other"]
    obs_id: str


class SitePulse(Model):
    site_id: str
    name: str
    richness_known: int
    unknown_rate: Prob
    noise_rate: Prob
    ndsi: Annotated[float, Field(ge=-1, le=1)] | None = None
    aci: float | None = None
    anthrophony_alerts: list[AnthrophonyAlert]


class CandidateTaxon(Model):
    id: str
    audio_cluster: str
    image_cluster: str
    shared_site_nights: int
    jaccard: Prob
    family_agreement: str | None = None
    priority: PriorityBreakdown


# ---------------------------------------------------------------- generic
class Page[T](BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[T]
    next_cursor: str | None
    total: int


class ErrorInfo(Model):
    code: str
    message: str
    detail: dict | None = None


class ErrorBody(Model):
    error: ErrorInfo


def band_for(p: float | None) -> Band | None:
    """High/Medium/Low band for a calibrated probability."""
    if p is None or math.isnan(p):
        return None
    return "high" if p >= 0.8 else "medium" if p >= 0.5 else "low"
