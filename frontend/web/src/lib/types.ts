// Mirrors backend/api/schemas.py. Hand-written until the API publishes OpenAPI
// (then `api-types.ts` is generated and this file re-exports from it).
export type Bucket = 'known' | 'unfamiliar' | 'ambiguous' | 'noise';
export type Modality = 'audio' | 'image' | 'tabular';
export type Band = 'high' | 'medium' | 'low';
export type Iucn = 'CR' | 'EN' | 'VU' | 'NT' | 'LC' | 'DD' | 'NE';
export interface Species { key: string; common: string; scientific: string; gbif_key?: number; iucn?: Iucn }
export interface SpeciesScore { species: Species; p: number }

export interface ModalityOpinion {
  present: boolean; quality: number; energy_norm: number; weight: number;
  evidence: Record<string, number>; novelty: number; p_noise: number;
  top: SpeciesScore[]; prediction_set?: string[];
}
export interface SpecMeta { px_per_s: number; height_px: number; f_min: number; f_max: number; scale: 'mel_htk'; colormap: 'magma' }
export interface Region { t0: number; t1: number; f0: number; f1: number; label: string; score: number }
export interface AudioEvidence extends ModalityOpinion {
  clip_url: string; isolated_url?: string; spectrogram_url: string; attribution_url?: string;
  spec_meta: SpecMeta; duration_s: number; sample_rate: number; snr_db: number;
  rain_energy: number; wind_energy: number; regions: Region[];
}
export interface Box { x: number; y: number; w: number; h: number; label: string; score: number }
export interface ImageEvidence extends ModalityOpinion {
  url: string; thumb_url: string; heatmap_url?: string; width: number; height: number; boxes: Box[];
  quality_detail: { blur: number; brightness: number; ir: boolean; occlusion: number };
}
export type Reason = 'novel' | 'conflict' | 'low_margin' | 'high_uncertainty' | 'low_quality' | 'noise' | 'confident';
export interface Fusion {
  bucket: Bucket; reason: Reason; top: SpeciesScore[]; prediction_set?: string[];
  weights: Partial<Record<Modality, number>>; conflict: number; uncertainty: number; novelty: number;
  closest_known?: { species: Species; similarity: number };
  would_resolve?: ('longer_recording' | 'clearer_photo' | 'second_modality')[];
  co_occurrence_hint?: boolean;
}
export interface Ecology {
  plausibility: number; elevation_m: number; species_elev_range_m?: [number, number]; month_prior?: number;
  nearby_records: number; flags: ('range_anomaly' | 'season_anomaly' | 'never_recorded_here')[];
}
export interface TaxonomyPlacement {
  family?: string; family_p?: number; genus?: string; genus_p?: number;
  rank?: 'species' | 'genus' | 'family' | 'order' | 'class'; name?: string; name_p?: number; common?: string;
  order?: string; animal_class?: string;
  source: 'animalclap' | 'biolingual' | 'bioclip2' | 'bioclip2.5' | 'perch2'; traits?: Record<string, { value: string; p: number }>;
}
export interface PriorityBreakdown {
  score: number; novelty: number; recurrence: number; ecological_anomaly: number;
  signal_clarity: number; cross_modal_support: number; iucn_weight: number;
}
export interface Explanation {
  en: string; ta?: string; source: ExplanationSource;
  evidence: { kind: 'audio_region' | 'image_box' | 'record' | 'reference' | 'metric'; ref: string; label: string }[];
}
export interface Reference { kind: 'audio' | 'image'; species: Species; url: string; thumb_url?: string; similarity: number }
export type InboxStatus = 'new' | 'investigating' | 'confirmed_known' | 'candidate_new' | 'artefact';

export interface Observation {
  id: string; site_id: string; lat: number; lon: number; elevation_m: number; location_blur_m?: number; recorded_at: string;
  audio?: AudioEvidence; image?: ImageEvidence; tabular?: ModalityOpinion;
  fusion: Fusion; ecology: Ecology; taxonomy_placement?: TaxonomyPlacement;
  cluster_id?: string; priority?: PriorityBreakdown; explanation: Explanation; references: Reference[];
  review?: { status: InboxStatus; note?: string; by?: string; at?: string };
}
export interface ObservationSummary {
  id: string; site_id: string; recorded_at: string; elevation_m: number; location_blur_m?: number;
  bucket: Bucket; headline_species?: Species; p?: number; band?: Band;
  modalities: Partial<Record<Modality, { present: boolean; weight: number }>>;
  conflict: number; thumb_url?: string; mini_spec_url?: string; priority?: number;
}
export interface Page<T> { items: T[]; next_cursor: string | null; total: number }
export interface Cluster {
  id: string; size: number; sites: string[]; nights: number; recurrence: number[];
  bio_purity: number; artefact_p: number; centroid: [number, number];
  taxonomy_placement?: TaxonomyPlacement; exemplars: ObservationSummary[];
  hour_histogram: number[]; priority: PriorityBreakdown; status: InboxStatus;
}
export interface InboxItem {
  id: string; kind: 'observation' | 'cluster'; ref_id: string; rank: number; priority: PriorityBreakdown;
  status: InboxStatus; note?: string; title: string; thumb_url?: string; why: string;
}
export interface MapPoints {
  id: string[]; x: number[]; y: number[]; bucket: Bucket[]; cluster: (string | null)[];
  site: string[]; hour: number[]; anchors: { species: Species; x: number; y: number }[];
}
export interface Detection { t0: number; t1: number; f0?: number; f1?: number; species?: Species; bucket: Bucket; p: number; obs_id?: string }
export interface Soundscape {
  id: string; site_id: string; start: string; duration_s: number;
  tiles: { t0: number; t1: number; url: string }[]; spec_meta: SpecMeta; clip_url: string; detections: Detection[];
}
export interface Site { id: string; name: string; lat: number; lon: number; elevation_m: number; count: number }
export interface Overview {
  processed: number; by_bucket: Record<Modality, Record<Bucket, number>>; new_clusters: number;
  top_priorities: InboxItem[]; data_health_score: number; sites: Site[];
  intake?: { status: 'waiting' | 'running' | 'done' | 'failed'; stage?: string; started_at?: string };
}
export interface Trends {
  richness_by_elev_month: { elev_band: string; month: number; species: number }[];
  activity_by_hour: { hour: number; count: number; bucket: Bucket }[];
  richness_by_elev: { elev_m: number; species: number }[];
  weather_vs_detection: { rain: number; wind: number; detections: number; site_id: string; date: string }[];
  anomalies: ObservationSummary[]; iucn: Record<string, number>;
}
export interface DataHealth {
  sources: { id: string; name: string; files: number; rows?: number; missing_pct: number; duplicates_removed: number;
    name_flags: number; label_issues: number; quarantined: number; licence: string; status: 'good' | 'warning' | 'serious' | 'critical' }[];
  name_flags: { source_name: string; matched: string; match_type: string; note: string }[];
  adaption_quality?: { before: number; after: number; metric: string };
  intake_stages?: { stage: string; status: string; seconds?: number }[];
}
export interface Thresholds { tau_noise: number; tau_novel: number; tau_conflict: number; tau_uncertainty: number; tau_margin: number }
export interface Metrics {
  known: { macro_f1: number; top1: number; cmap?: number };
  open_set: { auroc_near: number; auroc_far: number; fpr95: number; oscr?: number; open_f1: number; false_known_rate: number };
  discovery: { gcd_acc_all: number; gcd_acc_old: number; gcd_acc_new: number; ami: number };
  calibration: { ece: number; reliability: { bin: number; conf: number; acc: number; n: number }[] };
  robustness: { snr_db: number; open_f1: number; known_f1: number }[];
  ablations: { name: string; variant: string; metric: string; value: number }[];
  thresholds: Thresholds; lambda: number;
  item_scores: { id: string; novelty: number; is_unknown: boolean; is_noise: boolean; p_noise: number; sure?: boolean; true_bucket?: Bucket }[];
  models?: {
    id: 'photo' | 'audio' | 'ghost';
    scores: { key: string; value: number; low?: number; high?: number; n: number }[];
    made_by?: { at: string; git_commit: string | null; git_dirty?: boolean | null; config_sha256: string; seed: number } | null;
  }[];
}
export interface GhostTrend {
  region: string; species_id: string; sites: number; seen_change: number; corrected_change: number; change_low: number; change_high: number;
  verdict: 'decline' | 'increase' | 'no_clear_change'; seen_trend_misleading: boolean; seen_by_period: number[]; corrected_by_period: number[];
}
export interface GhostReport {
  species: Record<string, string>; periods: string[];
  score: { labels: number; labelled_sites: number; accuracy: number; accuracy_low: number; accuracy_high: number; best_simple_rule: number;
    real_losses: number; losses_found: number; losses_correct: number };
  site_changes: Record<string, number>; misleading_trends: number; trends: GhostTrend[]; budget: number; spent: number;
  visits: { site_id: string; region: string; cost: number; value: number; check_first: { species_id: string; present_now_probability: number; loss_probability: number }[] }[];
  regions: { region: string; mean_site_value: number; expected_losses_unlabelled_sites: number }[];
  data_fixes: Record<string, number>; made_at: string;
}
export type Stage = 'received' | 'quality' | 'noise_gate' | 'embeddings' | 'open_set' | 'fusion' | 'ecology' | 'taxonomy' | 'explanation' | 'done';
export interface AnalyzeEvent { job: string; stage: Stage; status: 'started' | 'done' | 'error'; ms?: number; detail?: string; observation_id?: string }
export type ExplanationSource = 'adaption' | 'adaption_local' | 'local' | 'template';
export interface Health { mode: string; store?: 'fixtures' | 'gold'; writer?: { ready: boolean; model: string; detail: string } }
