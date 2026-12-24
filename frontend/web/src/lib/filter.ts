// The feed's filters and sort orders, as the API applies them. Used where there is no API: mocks and the offline copy.
import type { ObservationSummary } from './types';

const NUMERIC = { priority: (s: ObservationSummary) => s.priority ?? -1, confidence: (s: ObservationSummary) => s.p ?? -1 };

export function filterObservations<T extends ObservationSummary & { species_text?: string }>(all: T[], q: URLSearchParams, tauConflict: number): T[] {
  const buckets = q.getAll('bucket'), sites = q.getAll('site').filter(Boolean);
  const modality = q.get('modality'), missing = q.get('missing'), from = q.get('from'), to = q.get('to');
  const conf = Number(q.get('conf_min') ?? 0), text = q.get('q')?.toLowerCase(), conflict = q.get('conflict');
  const rows = all.filter((s) => {
    const names = s.species_text ?? `${s.headline_species?.common ?? ''} ${s.headline_species?.scientific ?? ''}`.toLowerCase();
    return (!buckets.length || buckets.includes(s.bucket)) && (!sites.length || sites.includes(s.site_id))
      && (!from || s.recorded_at.slice(0, 10) >= from) && (!to || s.recorded_at.slice(0, 10) <= to)
      && (!modality || s.modalities[modality as 'audio']?.present) && (!missing || !s.modalities[missing as 'audio']?.present)
      && (!conf || (s.p ?? 0) >= conf) && (!conflict || (s.conflict >= tauConflict) === (conflict === 'true'))
      && (!text || s.id.includes(text) || names.includes(text));
  });
  const by = NUMERIC[q.get('sort') as keyof typeof NUMERIC];
  const order = (a: string, b: string) => (a < b ? 1 : a > b ? -1 : 0);
  return rows.sort((a, b) => (by ? by(b) - by(a) : order(a.recorded_at, b.recorded_at)) || order(a.id, b.id));
}
