// Deterministic mock data (seed 2026). Every bucket is produced by running lib/fusion.ts on the generated
// evidence, so the data obeys the fusion rules. All of it is invented and shown under the MOCK DATA ribbon.
import { decide } from '@/lib/fusion';
import { bandOf } from '@/lib/format';
import { DEFAULT_SPEC } from '@/lib/mel';
import { openSet } from '@/lib/openset';
import type {
  AnalyzeEvent, AudioEvidence, Bucket, Cluster, DataHealth, Detection, GhostReport, ImageEvidence, InboxItem, MapPoints, Metrics,
  ModalityOpinion, Observation, ObservationSummary, Overview, PriorityBreakdown, Site, Soundscape, Thresholds, Trends,
} from '@/lib/types';
import { frameBox, regionOf, type Call, type Scene, type Shape } from './media';
import { rng, type Rng } from './rng';
import { byKey, hasAudio, hasImage, KEYS, SPECIES, species, type MockSpecies } from './species';

export const THRESHOLDS: Thresholds = { tau_noise: 0.7, tau_novel: 0.38, tau_conflict: 0.4, tau_uncertainty: 0.5, tau_margin: 0.15 };
export const LAMBDA = 0.6;
export const HERO_OBS = 'obs_000417';
export const HERO_CLUSTER = 'clu_007';

const SITE_LIST: [string, string, number, number, number][] = [
  ['site_S01', 'Avalanche shola', 11.297, 76.585, 2040], ['site_S02', 'Mukurthi grassland', 11.38, 76.52, 2420],
  ['site_S03', 'Doddabetta slope', 11.401, 76.736, 2510], ['site_S04', 'Kotagiri edge', 11.43, 76.88, 1780],
  ['site_S05', 'Upper Bhavani', 11.233, 76.53, 2280], ['site_S06', 'Masinagudi scrub', 11.57, 76.64, 920],
  ['site_S07', 'Pykara wetland', 11.46, 76.6, 2080], ['site_S08', 'Coonoor tea edge', 11.35, 76.8, 1720],
];

const zero = () => Object.fromEntries(KEYS.map((k) => [k, 0])) as Record<string, number>;
const evidence = (top: Record<string, number>) => ({ ...zero(), ...top });
const round = (v: number, d = 3) => Math.round(v * 10 ** d) / 10 ** d;

type Kind = 'audio' | 'image' | 'both';
export interface FrameSpec { seed: number; shape: Shape | null; ir: boolean }
interface ClusterSeed { id: string; call: Omit<Call, 't0' | 'gain'>; artefact: boolean; family: string; genus?: string; group: MockSpecies['group']; sites: string[] }

/** Invented numbers in the shape of GET /api/ghost. Never the organiser's data. */
function buildGhost(r: Rng): GhostReport {
  const guilds = ['canopy_bird', 'ground_mammal', 'amphibian', 'nocturnal_mammal', 'understory_bird'];
  const species = Object.fromEntries(Array.from({ length: 10 }, (_, i) => [`SP${String(i + 1).padStart(2, '0')}`, guilds[i % 5]!]));
  const regions = ['CENTRAL', 'NORTH', 'SOUTH'], u = r.range;
  const trends = regions.flatMap((region) => Object.keys(species).map((species_id) => {
    const corrected = u(-0.4, 0.15), seen = corrected + u(-0.05, 0.25), w = u(0.03, 0.08), start = u(0.5, 0.8);
    const verdict = corrected + w < 0 ? 'decline' as const : corrected - w > 0 ? 'increase' as const : 'no_clear_change' as const;
    return { region, species_id, sites: 40, seen_change: seen, corrected_change: corrected, change_low: corrected - w, change_high: corrected + w, verdict,
      seen_trend_misleading: Math.abs(seen - corrected) > 0.1, seen_by_period: [0.5, 0.5 + seen / 2, 0.5 + seen], corrected_by_period: [start, start + corrected / 2, Math.max(0, start + corrected)] };
  }));
  const visits = Array.from({ length: 8 }, (_, i) => ({ site_id: `SITE-${900 + i}`, region: regions[i % 3]!, cost: 1 + (i % 3), value: 30 - 3 * i,
    check_first: Object.keys(species).slice(i % 6, (i % 6) + 3).map((species_id) => ({ species_id, present_now_probability: u(0.2, 0.8), loss_probability: u(0.1, 0.8) })) }));
  return {
    species, periods: ['W0', 'W1', 'W2'], trends, visits, misleading_trends: trends.filter((t) => t.seen_trend_misleading).length,
    score: { labels: 1000, labelled_sites: 50, accuracy: 0.9, accuracy_low: 0.88, accuracy_high: 0.92, best_simple_rule: 0.8, real_losses: 50, losses_found: 0.8, losses_correct: 0.7 },
    site_changes: { probable_real_loss: 60, misleading_probably_still_present: 25, misleading_probably_never_present: 13, unclear: 2 },
    budget: 15, spent: visits.reduce((n, v) => n + v.cost, 0), regions: regions.map((region, i) => ({ region, mean_site_value: 15 - 2 * i, expected_losses_unlabelled_sites: 40 - 5 * i })),
    data_fixes: { spelling_or_spaces: 100, duplicate_row_removed: 40, missing_marker: 30, impossible_value: 20 }, made_at: '2026-01-01T00:00:00Z',
  };
}

export function build() {
  const r = rng(2026);
  const scenes = new Map<string, Scene>();
  const frames = new Map<string, FrameSpec>();

  const families = ['Rhacophoridae', 'Nyctibatrachidae', 'Microhylidae', 'Micrixalidae', 'Gryllidae', 'Tettigoniidae', 'Rhacophoridae', 'Sciuridae', 'Agamidae'];
  const genera = ['Raorchestes', 'Nyctibatrachus', 'Uperodon', 'Micrixalus', undefined, 'Mecopoda', 'Raorchestes', 'Ratufa', undefined];
  const seeds: ClusterSeed[] = Array.from({ length: 12 }, (_, i) => {
    const artefact = i === 3 || i === 8 || i === 11;
    const bio = [0, 1, 2, 4, 5, 6, 7, 9, 10].indexOf(i);
    return {
      id: `clu_${String(i + 1).padStart(3, '0')}`, artefact,
      family: artefact ? 'none' : families[bio]!, genus: artefact ? undefined : genera[bio],
      group: ['Gryllidae', 'Tettigoniidae'].includes(families[bio] ?? '') ? 'insect' : 'amphibian',
      call: { f: r.range(1400, 6800), sweep: r.range(-600, 900), pulse: r.int(6, 40), len: r.range(0.35, 1.1) },
      sites: i === 6 ? ['site_S02', 'site_S05'] : [r.pick(SITE_LIST)[0], r.pick(SITE_LIST)[0]],
    };
  });
  seeds[6] = { ...seeds[6]!, family: 'Rhacophoridae', genus: 'Raorchestes', group: 'amphibian', call: { f: 2900, sweep: 700, pulse: 22, len: 0.55 } };

  const plan: [Bucket, Kind][] = [];
  const add = (n: number, b: Bucket, k: Kind) => { for (let i = 0; i < n; i++) plan.push([b, k]); };
  add(232, 'known', 'audio'); add(80, 'known', 'image'); add(18, 'known', 'both');
  add(52, 'unfamiliar', 'audio'); add(16, 'unfamiliar', 'image'); add(4, 'unfamiliar', 'both');
  add(48, 'ambiguous', 'audio'); add(24, 'ambiguous', 'image'); add(6, 'ambiguous', 'both');
  add(88, 'noise', 'audio'); add(30, 'noise', 'image'); add(2, 'noise', 'both');
  for (let i = plan.length - 1; i > 0; i--) { const j = r.int(0, i); [plan[i], plan[j]] = [plan[j]!, plan[i]!]; }
  const heroAt = 416;
  const swap = plan.findIndex(([b, k]) => b === 'unfamiliar' && k === 'both');
  [plan[heroAt], plan[swap]] = [plan[swap]!, plan[heroAt]!];

  const audioSpecies = SPECIES.filter(hasAudio);
  const imageSpecies = SPECIES.filter(hasImage);
  const bothSpecies = SPECIES.filter((s) => hasAudio(s) && hasImage(s));
  let unfamiliarAudio = 0;
  let otherCluster = 0;
  let noiseCount = 0;

  const observations: Observation[] = plan.map(([intent, kind], idx) => {
    const id = `obs_${String(idx + 1).padStart(6, '0')}`;
    const hero = id === HERO_OBS;
    const pool = kind === 'both' ? bothSpecies : kind === 'audio' ? audioSpecies : imageSpecies;
    let main = hero ? byKey.get('common_tree_frog')! : r.pick(pool);
    const other = r.pick(pool.filter((s) => s.key !== main.key));

    let cluster: ClusterSeed | undefined;
    if (intent === 'unfamiliar') {
      if (hero) cluster = seeds[6];
      else if (kind !== 'image') cluster = unfamiliarAudio % 4 === 0 ? seeds[6] : seeds[[0, 1, 2, 4, 5, 7, 9, 10][otherCluster++ % 8]!];
      if (kind !== 'image') unfamiliarAudio++;
    }
    if (intent === 'noise' && noiseCount++ % 5 === 0) cluster = seeds[[3, 8, 11][noiseCount % 3]!];

    let site = r.pick(SITE_LIST);
    if (cluster && intent === 'unfamiliar') { const id = r.pick(cluster.sites); site = SITE_LIST.find((s) => s[0] === id)!; }
    if (hero) site = SITE_LIST[1]!;
    if (cluster?.id === HERO_CLUSTER) main = byKey.get('common_tree_frog')!;

    const variant = intent === 'ambiguous' ? r.next() : 0;
    const conflict = intent === 'ambiguous' && kind === 'both';
    const nov = hero ? 0.59 : intent === 'unfamiliar' ? r.range(0.46, 0.9) : intent === 'noise' ? r.range(0.1, 0.3) : r.range(0.04, 0.3);
    const evFor = (which: 'audio' | 'image') => {
      if (intent === 'noise') return evidence({});
      if (intent === 'unfamiliar') return evidence({ [main.key]: r.range(3, 6), [other.key]: r.range(1, 3) });
      if (conflict) return evidence({ [which === 'audio' ? main.key : other.key]: r.range(300, 420) });
      if (intent === 'ambiguous') {
        if (variant < 0.55) { const a = r.range(60, 90); return evidence({ [main.key]: a, [other.key]: a * r.range(0.9, 0.99) }); }
        return evidence({ [main.key]: r.range(5, 9), [other.key]: r.range(2, 4) });
      }
      return evidence({ [main.key]: r.range(120, 520), [other.key]: r.range(0.3, 3) });
    };
    const opinion = (which: 'audio' | 'image'): ModalityOpinion => {
      const quality = round(hero ? (which === 'audio' ? 0.86 : 0.64) : r.range(0.68, 0.97));
      const energy_norm = round(intent === 'unfamiliar' ? r.range(0.3, 0.55) : r.range(0.05, 0.3));
      return {
        present: true, quality, energy_norm, weight: 0, evidence: evFor(which), novelty: round(nov),
        p_noise: round(intent === 'noise' ? r.range(0.76, 0.99) : r.range(0.02, 0.2)), top: [],
      };
    };
    const finish = (m: ModalityOpinion) => {
      const d = decide([m], LAMBDA, THRESHOLDS);
      m.weight = round(d.weights[0] ?? 0);
      m.top = intent === 'noise' ? [] : d.top.map((t) => ({ species: species(t.key), p: round(t.p) }));
      return m;
    };

    let audio: AudioEvidence | undefined;
    let image: ImageEvidence | undefined;
    const night = hero ? 17 : r.int(13, 19);
    const hour = hero ? 5 : r.next() < 0.6 ? r.pick([18, 19, 20, 21, 22, 4, 5, 6]) : r.int(0, 23);
    const recorded_at = `2026-12-${night}T${String(hour).padStart(2, '0')}:${String(hero ? 42 : r.int(0, 59)).padStart(2, '0')}:10+05:30`;

    if (kind !== 'image') {
      const shape = cluster && !cluster.artefact ? cluster.call : main.call ?? { f: r.range(1500, 6000), sweep: 0, pulse: 10, len: 0.6 };
      const calls: Call[] = intent === 'noise' ? [] : [0.35, 1.9, 3.5].slice(0, hero ? 3 : r.int(1, 3)).map((t) => ({
        ...shape, t0: round(t + r.range(0, 0.35), 2), gain: intent === 'ambiguous' && variant >= 0.55 ? 0.07 : r.range(0.22, 0.36),
      }));
      if (conflict && other.call) calls.push({ ...other.call, t0: 2.7, gain: 0.2 });
      const rain = intent === 'noise' ? r.next() < 0.6 : r.next() < 0.08;
      const ambience: Scene['ambience'] = rain ? 'rain' : intent === 'noise' ? 'wind' : 'forest';
      scenes.set(id, { seed: idx + 11, duration: 5, calls, ambience });
      audio = {
        ...finish(opinion('audio')), clip_url: `/media/audio/${id}.wav`, isolated_url: intent === 'noise' ? undefined : `/media/iso/${id}.wav`,
        spectrogram_url: `/media/spec/${id}.webp`, attribution_url: intent === 'noise' ? undefined : `/media/attr/${id}.png`,
        spec_meta: DEFAULT_SPEC, duration_s: 5, sample_rate: 32000, snr_db: round(intent === 'noise' ? r.range(-4, 3) : r.range(8, 22), 1),
        rain_energy: round(rain ? r.range(0.55, 0.9) : r.range(0, 0.12)), wind_energy: round(ambience === 'wind' ? r.range(0.5, 0.85) : r.range(0.02, 0.2)),
        regions: calls.map((c) => regionOf(c, 'call', round(r.range(0.72, 0.97), 2))),
      };
    }
    if (kind !== 'audio') {
      const seed = idx + 101;
      const shape: Shape | null = intent === 'noise' ? null : main.group === 'insect' ? 'insect' : main.group;
      const ir = hour < 6 || hour > 18;
      frames.set(id, { seed, shape, ir });
      const b = frameBox(seed);
      image = {
        ...finish(opinion('image')), url: `/media/img/${id}.svg`, thumb_url: `/media/img/${id}.svg`, width: 1280, height: 960,
        boxes: shape ? [{ x: b.x, y: b.y, w: b.w, h: b.h, label: 'animal', score: round(r.range(0.71, 0.98), 2) }] : [],
        quality_detail: { blur: round(r.range(0.04, 0.35)), brightness: round(ir ? r.range(0.2, 0.4) : r.range(0.45, 0.75)), ir, occlusion: round(r.range(0, 0.3)) },
      };
    }

    const mods = [audio, image].filter(Boolean) as ModalityOpinion[];
    const d = decide(mods, LAMBDA, THRESHOLDS);
    const elevation_m = site[4] + r.int(-60, 60);
    const range = main.elev;
    const outOfRange = elevation_m < range[0] || elevation_m > range[1];
    const unfamiliar = d.bucket === 'unfamiliar';
    const closest = unfamiliar ? { species: species(main.key), similarity: round(1 - d.novelty, 2) } : undefined;
    const nearby = unfamiliar ? 0 : outOfRange ? r.int(0, 2) : r.int(3, 60);
    const flags: Observation['ecology']['flags'] = [];
    if (d.bucket !== 'noise' && outOfRange) flags.push('range_anomaly');
    if (unfamiliar) flags.push('never_recorded_here');

    const top = d.bucket === 'known' || d.bucket === 'ambiguous' ? d.top.map((t) => ({ species: species(t.key), p: round(t.p) })) : [];
    const name = top[0]?.species.common;
    const second = top[1]?.species.common;
    const en = {
      known: `The evidence points to ${name}. The call shape and recording quality are consistent, and the site is within its expected setting.`,
      unfamiliar: `A biological signal that does not match any trained species. The closest known one is ${closest?.species.common} at similarity ${closest?.similarity.toFixed(2)}, which is not a match. No name is assigned.`,
      ambiguous: `The system cannot separate ${name} from ${second} with confidence. A second modality or a cleaner capture would resolve it.`,
      noise: 'No animal signal stands out from the background. It is kept as environmental noise.',
    }[d.bucket];
    const ta = {
      known: `சான்றுகள் ${name} என்பதைக் காட்டுகின்றன. பதிவின் தரமும் இடமும் இதற்குப் பொருந்துகின்றன.`,
      unfamiliar: `பயிற்சி பெற்ற எந்த இனத்துடனும் பொருந்தாத உயிரியல் சைகை. மிக அருகிலுள்ளது ${closest?.species.common} (ஒற்றுமை ${closest?.similarity.toFixed(2)}), ஆனால் பொருத்தம் அல்ல. பெயர் எதுவும் தரப்படவில்லை.`,
      ambiguous: `${name}, ${second} ஆகியவற்றை உறுதியாகப் பிரிக்க முடியவில்லை. இன்னொரு வகைச் சான்று தேவை.`,
      noise: 'பின்னணி ஒலியைத் தவிர விலங்கு சைகை இல்லை. இது சுற்றுச்சூழல் இரைச்சல்.',
    }[d.bucket];

    const prio: PriorityBreakdown = {
      score: 0, novelty: round(d.novelty), recurrence: round(cluster && !cluster.artefact ? (cluster.id === HERO_CLUSTER ? 0.92 : r.range(0.2, 0.7)) : r.range(0, 0.15)),
      ecological_anomaly: round(flags.length ? r.range(0.6, 0.95) : r.range(0, 0.2)), signal_clarity: round(d.bucket === 'noise' ? 0.1 : mods[0]!.quality),
      cross_modal_support: round(audio && image ? 1 - d.conflict : 0), iucn_weight: round(['EN', 'VU'].includes(main.iucn ?? '') ? 0.8 : main.iucn === 'NT' ? 0.5 : 0.2),
    };
    prio.score = score(prio, d.bucket);

    return {
      id, site_id: site[0], lat: round(site[2] + r.range(-0.012, 0.012), 4), lon: round(site[3] + r.range(-0.012, 0.012), 4),
      elevation_m, recorded_at, audio, image,
      fusion: {
        bucket: d.bucket, reason: d.reason, top, prediction_set: d.bucket === 'known' ? [name!] : d.bucket === 'ambiguous' ? [name!, second!] : undefined,
        weights: { ...(audio ? { audio: audio.weight } : {}), ...(image ? { image: image.weight } : {}) },
        conflict: round(d.conflict), uncertainty: round(d.uncertainty), novelty: round(d.novelty), closest_known: closest,
        would_resolve: d.bucket === 'ambiguous' ? (audio && image ? ['longer_recording', 'clearer_photo'] : ['second_modality', audio ? 'longer_recording' : 'clearer_photo']) : undefined,
        co_occurrence_hint: d.co_occurrence_hint || undefined,
      },
      ecology: { plausibility: round(outOfRange ? r.range(0.15, 0.4) : r.range(0.6, 0.95)), elevation_m, species_elev_range_m: range, month_prior: round(r.range(0.3, 0.9)), nearby_records: nearby, flags },
      taxonomy_placement: unfamiliar || d.bucket === 'ambiguous' ? {
        family: cluster?.family ?? 'Rhacophoridae', family_p: round(r.range(0.55, 0.86)), genus: cluster?.genus, genus_p: cluster?.genus ? round(r.range(0.3, 0.6)) : undefined,
        source: audio ? 'animalclap' : 'bioclip2',
        traits: { activity: { value: 'nocturnal', p: round(r.range(0.6, 0.9)) }, habitat: { value: 'shola stream edge', p: round(r.range(0.4, 0.8)) } },
      } : undefined,
      cluster_id: cluster?.id, priority: prio,
      explanation: {
        en, ta, source: 'template',
        evidence: [
          ...(audio?.regions[0] ? [{ kind: 'audio_region' as const, ref: '0', label: 'highlighted call' }] : []),
          ...(image?.boxes[0] ? [{ kind: 'image_box' as const, ref: '0', label: 'detected animal' }] : []),
        ],
      },
      references: d.bucket === 'noise' ? [] : [main, other, r.pick(pool)].map((s, i) => ({
        kind: audio && s.call ? 'audio' as const : 'image' as const, species: species(s.key),
        url: audio && s.call ? `/media/ref/${s.key}.wav` : `/media/ref/${s.key}.svg`,
        thumb_url: audio && s.call ? `/media/refspec/${s.key}.webp` : `/media/ref/${s.key}.svg`,
        similarity: round(i === 0 ? 1 - d.novelty : (1 - d.novelty) * r.range(0.6, 0.9), 2),
      })),
    };
  });

  const byId = new Map(observations.map((o) => [o.id, o]));
  const summaries = observations.map(summary).sort((a, b) => b.recorded_at.localeCompare(a.recorded_at));

  const clusters: Cluster[] = seeds.map((c, i) => {
    const members = observations.filter((o) => o.cluster_id === c.id);
    const nights = [...new Set(members.map((m) => m.recorded_at.slice(0, 10)))];
    const hours = new Array<number>(24).fill(0);
    members.forEach((m) => hours[Number(m.recorded_at.slice(11, 13))]!++);
    const hero = c.id === HERO_CLUSTER;
    const angle = i * 2.399963;
    const prio: PriorityBreakdown = {
      score: 0, novelty: c.artefact ? 0.2 : hero ? 0.74 : round(r.range(0.45, 0.72)), recurrence: round(Math.min(1, nights.length / 7)),
      ecological_anomaly: c.artefact ? 0 : hero ? 0.88 : round(r.range(0.2, 0.7)), signal_clarity: c.artefact ? 0.15 : round(r.range(0.6, 0.9)),
      cross_modal_support: hero ? 0.55 : round(r.range(0, 0.2)), iucn_weight: c.artefact ? 0 : hero ? 0.6 : round(r.range(0.1, 0.5)),
    };
    prio.score = score(prio, c.artefact ? 'noise' : 'unfamiliar');
    return {
      id: c.id, size: members.length, sites: [...new Set(members.map((m) => m.site_id))], nights: nights.length,
      recurrence: [13, 14, 15, 16, 17, 18, 19].map((n) => members.filter((m) => m.recorded_at.slice(8, 10) === String(n)).length),
      bio_purity: round(c.artefact ? r.range(0.05, 0.2) : hero ? 0.93 : r.range(0.7, 0.92)), artefact_p: round(c.artefact ? r.range(0.7, 0.93) : r.range(0.02, 0.2)),
      centroid: [round(Math.cos(angle) * (26 + (i % 3) * 9)), round(Math.sin(angle) * (26 + (i % 3) * 9))],
      taxonomy_placement: c.artefact ? undefined : { family: c.family, family_p: round(r.range(0.6, 0.85)), genus: c.genus, genus_p: c.genus ? round(r.range(0.3, 0.6)) : undefined, source: 'animalclap', traits: { activity: { value: 'nocturnal', p: 0.81 } } },
      exemplars: members.slice(0, 12).map(summary), hour_histogram: hours, priority: prio,
      status: c.artefact ? 'artefact' : hero ? 'candidate_new' : 'new',
    };
  });
  clusters.sort((a, b) => b.priority.score - a.priority.score);

  const map = buildMap(r, observations, clusters);
  const inbox = buildInbox(observations, clusters);
  const sites: Site[] = SITE_LIST.map(([id, name, lat, lon, elevation_m]) => ({ id, name, lat, lon, elevation_m, count: observations.filter((o) => o.site_id === id).length }));

  const by_bucket = { audio: {}, image: {}, tabular: {} } as Overview['by_bucket'];
  for (const m of ['audio', 'image', 'tabular'] as const) {
    for (const b of ['known', 'unfamiliar', 'ambiguous', 'noise'] as const) by_bucket[m][b] = observations.filter((o) => o[m] && o.fusion.bucket === b).length;
  }
  const overview: Overview = {
    processed: observations.length, by_bucket, new_clusters: clusters.filter((c) => c.artefact_p < 0.5).length,
    top_priorities: inbox.slice(0, 5), data_health_score: 87, sites, intake: { status: 'waiting', stage: 'Waiting for organiser data' },
  };

  return { observations, byId, summaries, clusters, map, inbox, overview, scenes, frames, soundscapes: buildSoundscapes(r, scenes, observations), trends: buildTrends(r, observations), health, metrics: buildMetrics(r), ghost: buildGhost(r) };
}

function score(p: PriorityBreakdown, bucket: Bucket): number {
  // mock weighting; the real formula comes from the backend
  const v = 0.3 * p.novelty + 0.2 * p.recurrence + 0.15 * p.ecological_anomaly + 0.15 * p.signal_clarity + 0.1 * p.cross_modal_support + 0.1 * p.iucn_weight;
  return Math.round(100 * (bucket === 'noise' ? v * 0.25 : v));
}

export function summary(o: Observation): ObservationSummary {
  const known = o.fusion.bucket === 'known';
  const p = o.fusion.top[0]?.p;
  return {
    id: o.id, site_id: o.site_id, recorded_at: o.recorded_at, elevation_m: o.elevation_m, bucket: o.fusion.bucket,
    headline_species: known ? o.fusion.top[0]?.species : undefined, p: known ? p : undefined, band: known && p !== undefined ? bandOf(p) : undefined,
    modalities: {
      audio: { present: !!o.audio, weight: o.audio?.weight ?? 0 },
      image: { present: !!o.image, weight: o.image?.weight ?? 0 },
    },
    conflict: o.fusion.conflict, thumb_url: o.image?.thumb_url, mini_spec_url: o.audio?.spectrogram_url, priority: o.priority?.score,
  };
}

function buildMap(r: Rng, observations: Observation[], clusters: Cluster[]): MapPoints {
  const anchors = SPECIES.map((s, i) => {
    const a = i * 2.399963 + 1.1, d = 38 + 11 * (i % 4);
    return { species: species(s.key), x: Math.cos(a) * d, y: Math.sin(a) * d };
  });
  const at = new Map(anchors.map((a) => [a.species.key, a]));
  const m: MapPoints = { id: [], x: [], y: [], bucket: [], cluster: [], site: [], hour: [], anchors };
  const push = (id: string, x: number, y: number, o: Observation) => {
    m.id.push(id); m.x.push(Math.round(x * 100) / 100); m.y.push(Math.round(y * 100) / 100);
    m.bucket.push(o.fusion.bucket); m.cluster.push(o.cluster_id ?? null); m.site.push(o.site_id); m.hour.push(Number(o.recorded_at.slice(11, 13)));
  };
  const centre = (o: Observation): [number, number, number] => {
    const c = clusters.find((x) => x.id === o.cluster_id);
    if (c) return [c.centroid[0], c.centroid[1], 2.4];
    if (o.fusion.bucket === 'noise') return [-66, -52, 11];
    const main = Object.entries((o.audio ?? o.image)!.evidence).sort((a, b) => b[1] - a[1])[0]![0];
    const a = at.get(main)!;
    return [a.x, a.y, o.fusion.bucket === 'known' ? 3 : 8];
  };
  observations.forEach((o) => { const [x, y, s] = centre(o); push(o.id, x + r.gauss() * s, y + r.gauss() * s, o); });
  for (let i = 0; m.id.length < 20000; i++) {
    const o = observations[r.int(0, observations.length - 1)]!;
    const [x, y, s] = centre(o);
    push(`pt_${i}`, x + r.gauss() * s * 1.5, y + r.gauss() * s * 1.5, o);
  }
  return m;
}

function buildInbox(observations: Observation[], clusters: Cluster[]): InboxItem[] {
  const items: Omit<InboxItem, 'rank'>[] = [
    ...clusters.map((c) => ({
      id: `inb_${c.id}`, kind: 'cluster' as const, ref_id: c.id, priority: c.priority, status: c.status,
      title: c.artefact_p >= 0.5 ? `Probable artefact cluster ${c.id}` : `Unfamiliar biological · recurring cluster ${c.id}`,
      why: c.artefact_p >= 0.5 ? 'Low biological purity; likely weather or hardware noise.' : `${c.size} signals over ${c.nights} nights at ${c.sites.length} sites, none matching a trained species.`,
      thumb_url: c.exemplars[0]?.mini_spec_url ?? c.exemplars[0]?.thumb_url,
    })),
    ...observations.filter((o) => o.fusion.bucket === 'unfamiliar').sort((a, b) => b.priority!.score - a.priority!.score).slice(0, 14).map((o) => ({
      id: `inb_${o.id}`, kind: 'observation' as const, ref_id: o.id, priority: o.priority!, status: 'new' as const,
      title: `Unfamiliar biological · ${o.id}`, why: `Novelty ${o.fusion.novelty.toFixed(2)}${o.ecology.flags.length ? ', never recorded at this site' : ''}.`,
      thumb_url: o.audio?.spectrogram_url ?? o.image?.thumb_url,
    })),
  ];
  const lead = `inb_${HERO_CLUSTER}`;
  // the demo's hero cluster leads the queue, so its (mock) score must be the highest too
  const hero = items.find((x) => x.id === lead)!;
  hero.priority.score = Math.min(100, Math.max(hero.priority.score, ...items.filter((x) => x !== hero).map((x) => x.priority.score + 1)));
  return items.sort((a, b) => (a.id === lead ? -1 : b.id === lead ? 1 : b.priority.score - a.priority.score)).slice(0, 25).map((x, i) => ({ ...x, rank: i + 1 }));
}

function buildSoundscapes(r: Rng, scenes: Map<string, Scene>, observations: Observation[]): Soundscape[] {
  // each detection opens a representative observation of the same kind
  const link = (bucket: Bucket, key?: string) => observations.find((o) => o.audio && o.fusion.bucket === bucket && (!key || o.fusion.top[0]?.species.key === key))?.id;
  return [['sc_000045', 'site_S02'], ['sc_000046', 'site_S05'], ['sc_000047', 'site_S01']].map(([id, site_id], n) => {
    const detections: Detection[] = [];
    const calls: Call[] = [];
    const voices = [byKey.get('field_cricket')!, byKey.get('asian_common_toad')!, byKey.get('common_tree_frog')!, byKey.get('sambar')!];
    const emit = (t0: number, shape: NonNullable<MockSpecies['call']>, bucket: Bucket, key?: string) => {
      const c: Call = { ...shape, t0, gain: r.range(0.12, 0.3) };
      calls.push(c);
      const reg = regionOf(c);
      detections.push({ t0, t1: t0 + c.len, f0: reg.f0, f1: reg.f1, species: key ? species(key) : undefined, bucket, p: Math.round(r.range(0.6, 0.95) * 100) / 100, obs_id: link(bucket, key) });
    };
    voices.forEach((v, i) => { for (let t = r.range(1, 12); t < 236; t += r.range(5, 16 + i * 8)) emit(Math.round(t * 10) / 10, v.call!, 'known', v.key); });
    for (let t = 20 + n * 7; t < 230; t += r.range(14, 30)) emit(Math.round(t * 10) / 10, { f: 2900, sweep: 700, pulse: 22, len: 0.55 }, 'unfamiliar');
    detections.push({ t0: 150, t1: 178, bucket: 'noise', p: 0.91 });
    detections.sort((a, b) => a.t0 - b.t0);
    scenes.set(id!, { seed: 900 + n, duration: 240, calls, ambience: 'forest' });
    return {
      id: id!, site_id: site_id!, start: `2026-12-1${7 + n}T05:30:00+05:30`, duration_s: 240, spec_meta: DEFAULT_SPEC, clip_url: `/media/audio/${id}.wav`,
      tiles: Array.from({ length: 24 }, (_, i) => ({ t0: i * 10, t1: i * 10 + 10, url: `/media/tile/${id}_${i}.webp` })), detections,
    };
  });
}

function buildTrends(r: Rng, observations: Observation[]): Trends {
  const bands = ['900–1400', '1400–1900', '1900–2300', '2300–2700'];
  const hours = Array.from({ length: 24 }, (_, hour) => hour);
  return {
    richness_by_elev_month: bands.flatMap((elev_band, b) => Array.from({ length: 12 }, (_, i) => ({ elev_band, month: i + 1, species: Math.round(6 + 3 * b + 5 * Math.max(0, Math.sin((i - 3) / 2)) + r.range(0, 3)) }))),
    activity_by_hour: (['known', 'unfamiliar', 'ambiguous'] as const).flatMap((bucket) => hours.map((hour) => ({ hour, bucket, count: observations.filter((o) => o.fusion.bucket === bucket && Number(o.recorded_at.slice(11, 13)) === hour).length }))),
    richness_by_elev: [900, 1200, 1500, 1800, 2100, 2400].map((elev_m) => ({ elev_m, species: Math.round(9 + (elev_m - 900) / 190 - Math.max(0, elev_m - 2100) / 80 + r.range(0, 2)) })),
    weather_vs_detection: Array.from({ length: 70 }, (_, i) => {
      const rain = r.range(0, 1), wind = r.range(0, 1);
      return { rain: Math.round(rain * 100) / 100, wind: Math.round(wind * 100) / 100, detections: Math.round(Math.max(1, 38 - 24 * rain - 9 * wind + r.gauss() * 4)), site_id: r.pick(SITE_LIST)[0], date: `2026-12-${13 + (i % 7)}` };
    }),
    anomalies: observations.filter((o) => o.ecology.flags.includes('range_anomaly')).slice(0, 12).map(summary),
    iucn: observations.filter((o) => o.fusion.bucket === 'known').reduce<Record<string, number>>((acc, o) => { const k = o.fusion.top[0]!.species.iucn ?? 'Not set'; acc[k] = (acc[k] ?? 0) + 1; return acc; }, {}),
  };
}

const src = (id: string, name: string, files: number, missing_pct: number, duplicates_removed: number, name_flags: number, label_issues: number, quarantined: number, licence: string, status: 'good' | 'warning' | 'serious' | 'critical') =>
  ({ id, name, files, missing_pct, duplicates_removed, name_flags, label_issues, quarantined, licence, status });
const health: DataHealth = {
  sources: [
    src('animalclap', 'AnimalCLAP audio', 2010, 1.8, 14, 9, 22, 6, 'per clip (mostly CC-BY-NC)', 'warning'),
    src('insectset', 'InsectSet459', 396, 0.2, 2, 3, 4, 0, 'CC-BY / CC0', 'good'),
    src('birdclef', 'BirdCLEF (auxiliary + soundscapes)', 750, 0, 1, 0, 0, 0, 'competition rules', 'good'),
    src('esc50', 'ESC-50', 2000, 0, 0, 0, 0, 0, 'CC BY-NC 3.0', 'good'),
    src('gbif', 'GBIF registry', 1, 14.6, 1240, 31, 0, 88, 'per dataset (DOI)', 'warning'),
    src('wcs', 'WCS camera traps', 2310, 3.1, 57, 4, 36, 12, 'CDLA-Permissive 1.0', 'warning'),
    src('lila', 'SWG + Small Animals', 806, 2.4, 9, 2, 7, 3, 'per dataset (verify)', 'warning'),
    src('inat', 'iNaturalist', 2980, 0.6, 21, 6, 11, 5, 'per photo', 'good'),
    src('dem', 'Elevation (DEM)', 1, 0, 0, 0, 0, 0, 'Copernicus', 'good'),
    src('organiser', 'Organiser data', 0, 0, 0, 0, 0, 0, 'organiser terms', 'serious'),
  ],
  name_flags: [
    { source_name: 'Bos gaurus', matched: 'Bos frontalis', match_type: 'SYNONYM', note: 'Keep "gaur / Bos gaurus" for display; filter records by verbatim name.' },
    { source_name: 'Nilgiritragus hylocrius', matched: 'Hemitragus hylocrius', match_type: 'SYNONYM', note: 'Join on the accepted key; display Nilgiritragus.' },
    { source_name: 'Muntiacus vaginalis', matched: 'Muntiacus muntjak', match_type: 'SYNONYM', note: 'Same species in audio and images.' },
  ],
  adaption_quality: { before: 0.62, after: 0.88, metric: 'record completeness' },
  intake_stages: ['copy', 'inventory', 'profile', 'adapters', 'names + checks', 'hand-off'].map((stage) => ({ stage, status: 'waiting' })),
};

function buildMetrics(r: Rng): Metrics {
  const clip = (v: number) => Math.round(Math.min(0.99, Math.max(0.01, v)) * 1000) / 1000;
  const item_scores: Metrics['item_scores'] = Array.from({ length: 400 }, (_, i) => {
    const is_noise = i >= 380, is_unknown = i >= 290 && i < 380;
    return {
      id: `t_${i}`, is_unknown, is_noise, novelty: clip(is_unknown ? 0.56 + r.gauss() * 0.17 : 0.2 + r.gauss() * 0.11),
      p_noise: clip(is_noise ? 0.86 + r.gauss() * 0.09 : 0.14 + r.gauss() * 0.12),
    };
  });
  const auroc = (pos: number[], neg: number[]) => pos.reduce((a, p) => a + neg.reduce((b, n) => b + (p > n ? 1 : p === n ? 0.5 : 0), 0), 0) / (pos.length * neg.length);
  const neg = item_scores.filter((x) => !x.is_unknown && !x.is_noise).map((x) => x.novelty);
  const unk = item_scores.filter((x) => x.is_unknown).map((x) => x.novelty);
  const sorted = [...unk].sort((a, b) => a - b);
  const tau95 = sorted[Math.floor(sorted.length * 0.05)]!;
  const os = openSet(item_scores, THRESHOLDS.tau_novel, THRESHOLDS.tau_noise);
  return {
    known: { macro_f1: 0.79, top1: 0.84, cmap: 0.74 },
    open_set: { auroc_near: auroc(unk.filter((v) => v < 0.62), neg), auroc_far: auroc(unk.filter((v) => v >= 0.5), neg), fpr95: neg.filter((v) => v >= tau95).length / neg.length, open_f1: os.f1, false_known_rate: os.falseKnown },
    discovery: { gcd_acc_all: 0.68, gcd_acc_old: 0.77, gcd_acc_new: 0.54, ami: 0.61 },
    calibration: { ece: 0.043, reliability: Array.from({ length: 10 }, (_, b) => ({ bin: b, conf: (b + 0.5) / 10, acc: clip((b + 0.5) / 10 - 0.05 * Math.sin((b / 9) * Math.PI) + r.gauss() * 0.012), n: 8 + b * b })) },
    robustness: [20, 10, 5, 0].map((snr_db, i) => ({ snr_db, open_f1: [0.76, 0.71, 0.63, 0.49][i]!, known_f1: [0.79, 0.73, 0.64, 0.47][i]! })),
    ablations: [['Pseudo-labels', 'off', 0.74], ['Pseudo-labels', 'on', 0.79], ['Chunk filter', 'off', 0.76], ['Chunk filter', 'on', 0.79], ['Outlier exposure', 'off', 0.72], ['Outlier exposure', 'on', 0.79], ['Fusion', 'static average', 0.75], ['Fusion', 'QMF', 0.77], ['Fusion', 'TMC', 0.78], ['Fusion', 'TMC + QMF', 0.79]]
      .map(([name, variant, value]) => ({ name: name as string, variant: variant as string, metric: 'macro-F1', value: value as number })),
    thresholds: THRESHOLDS, lambda: LAMBDA, item_scores,
  };
}

export const analyzeScript: Omit<AnalyzeEvent, 'job' | 'status'>[] = [
  { stage: 'received', ms: 40, detail: 'file accepted' }, { stage: 'quality', ms: 210, detail: 'SNR and blur measured' },
  { stage: 'noise_gate', ms: 180, detail: 'biological signal present' }, { stage: 'embeddings', ms: 920, detail: 'frozen encoder' },
  { stage: 'open_set', ms: 140, detail: 'distance to known prototypes' }, { stage: 'fusion', ms: 30, detail: 'evidential fusion' },
  { stage: 'ecology', ms: 90, detail: 'elevation and records checked (flag only)' }, { stage: 'taxonomy', ms: 260, detail: 'family placement' },
  { stage: 'explanation', ms: 120, detail: 'evidence text assembled' },
];
