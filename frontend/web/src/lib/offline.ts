// Reads the exported copy (backend/api/export_snapshot.py) in place of the API: one JSON file per GET.
import { filterObservations } from './filter';
import type { Metrics, ObservationSummary, Page } from './types';

export const OFFLINE = import.meta.env.VITE_OFFLINE === '1';

const file = (path: string) => fetch(`/snapshot${path}.json`).then((res) =>
  // some static servers answer an unknown path with index.html instead of a 404
  (res.ok && !res.headers.get('content-type')?.includes('json') ? new Response(null, { status: 404, statusText: 'Not Found' }) : res));

let list: Promise<[ObservationSummary[], number]> | undefined;
const read = async <T>(path: string) => {
  const res = await file(path);
  if (!res.ok) throw new Error(`${path}: ${res.statusText}`);
  return (await res.json()) as T;
};

export async function offlineGet(path: string): Promise<Response> {
  const [name = '', query] = path.split('?');
  if (name !== '/observations') return file(name);
  list ??= Promise.all([read<Page<ObservationSummary>>(name).then((p) => p.items), read<Metrics>('/metrics').then((m) => m.thresholds.tau_conflict)])
    .catch((e: unknown) => { list = undefined; throw e; });
  const [all, tauConflict] = await list;
  const items = filterObservations(all, new URLSearchParams(query), tauConflict);
  return Response.json({ items, next_cursor: null, total: items.length } satisfies Page<ObservationSummary>);
}
