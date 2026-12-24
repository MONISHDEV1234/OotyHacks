import { describe, expect, it } from 'vitest';
import { filterObservations } from './filter';
import type { ObservationSummary } from './types';

const row = (id: string, x: Partial<ObservationSummary> & { species_text?: string }) => ({
  id, site_id: 's1', recorded_at: '2026-12-01T10:00:00+05:30', elevation_m: 0, bucket: 'known' as const, conflict: 0,
  modalities: { image: { present: true, weight: 1 }, audio: { present: false, weight: 0 } }, ...x,
});
const all = [
  row('obs_1', { p: 0.9, priority: 5, species_text: 'tiger tiger panthera tigris' }),
  row('obs_2', { bucket: 'unfamiliar', priority: 80, recorded_at: '2026-12-03T10:00:00+05:30', conflict: 0.5, species_text: 'tiger' }),
  row('obs_3', { bucket: 'noise', site_id: 's2', recorded_at: '2026-12-02T10:00:00+05:30', modalities: { audio: { present: true, weight: 1 } } }),
];
const ids = (q: string) => filterObservations(all, new URLSearchParams(q), 0.35).map((s) => s.id);

describe('filterObservations', () => {
  it('sorts newest first by default, and by priority or confidence on request', () => {
    expect(ids('')).toEqual(['obs_2', 'obs_3', 'obs_1']);
    expect(ids('sort=priority')).toEqual(['obs_2', 'obs_1', 'obs_3']);
    expect(ids('sort=confidence')[0]).toBe('obs_1');
  });
  it('applies each filter', () => {
    expect(ids('bucket=known&bucket=noise')).toEqual(['obs_3', 'obs_1']);
    expect(ids('site=s2')).toEqual(['obs_3']);
    expect(ids('modality=audio')).toEqual(['obs_3']);
    expect(ids('missing=audio')).toEqual(['obs_2', 'obs_1']);
    expect(ids('conf_min=0.8')).toEqual(['obs_1']);
    expect(ids('conflict=true')).toEqual(['obs_2']);
    expect(ids('from=2026-12-02')).toEqual(['obs_2', 'obs_3']);
  });
  it('finds an unfamiliar animal by its candidate species, as the API does', () => {
    expect(ids('q=Tiger')).toEqual(['obs_2', 'obs_1']);
    expect(ids('q=obs_3')).toEqual(['obs_3']);
  });
});
