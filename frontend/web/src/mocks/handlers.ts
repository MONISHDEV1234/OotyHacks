import { delay, http, HttpResponse } from 'msw';
import type { AnalyzeEvent, InboxStatus } from '@/lib/types';
import { analyzeScript, build, HERO_OBS, summary } from './fixtures';
import { attribution, frame, regionOf, spectrogram, synth, wav, type Scene } from './media';
import { byKey } from './species';

const db = build();
const cache = new Map<string, Promise<Blob>>();
const media = (key: string, make: () => Promise<Blob> | Blob) => {
  if (!cache.has(key)) cache.set(key, Promise.resolve(make()));
  return cache.get(key)!.then((b) => new HttpResponse(b, { headers: { 'Content-Type': b.type, 'Cache-Control': 'max-age=86400' } }));
};
const stem = (file: unknown) => String(file).replace(/\.\w+$/, '');
const svg = (text: string) => new Blob([text], { type: 'image/svg+xml' });
const notFound = () => HttpResponse.json({ error: { code: 'not_found', message: 'Not found' } }, { status: 404 });
const refScene = (key: string): Scene => {
  const call = byKey.get(key)?.call ?? { f: 1500, sweep: 0, pulse: 10, len: 0.6 };
  return { seed: 5, duration: 3, ambience: 'forest', calls: [0.3, 1.7].map((t0) => ({ ...call, t0, gain: 0.3 })) };
};
const scene = (id: string) => db.scenes.get(id);
let jobs = 0;
const jobResult = new Map<string, string>();

export const handlers = [
  http.get('/api/health', () => HttpResponse.json({ ok: true, mode: 'mock', models_ready: false })),
  http.get('/api/overview', () => HttpResponse.json({ ...db.overview, top_priorities: db.inbox.slice(0, 5) })),
  http.get('/api/observations', ({ request }) => {
    const q = new URL(request.url).searchParams;
    const buckets = q.getAll('bucket'), modality = q.get('modality'), site = q.get('site'), missing = q.get('missing');
    const from_ = q.get('from'), to = q.get('to');
    const conf = Number(q.get('conf_min') ?? 0), text = q.get('q')?.toLowerCase(), sort = q.get('sort') ?? 'time';
    const rows = db.summaries.filter((s) =>
      (!buckets.length || buckets.includes(s.bucket)) && (!site || s.site_id === site) &&
      (!from_ || s.recorded_at.slice(0, 10) >= from_) && (!to || s.recorded_at.slice(0, 10) <= to) &&
      (!modality || s.modalities[modality as 'audio']?.present) && (!missing || !s.modalities[missing as 'audio']?.present) &&
      (!conf || (s.p ?? 0) >= conf) && (q.get('conflict') !== 'true' || s.conflict >= db.metrics.thresholds.tau_conflict) &&
      (!text || s.id.includes(text) || s.headline_species?.common.toLowerCase().includes(text) || s.headline_species?.scientific.toLowerCase().includes(text)));
    if (sort === 'priority') rows.sort((a, b) => (b.priority ?? 0) - (a.priority ?? 0));
    if (sort === 'confidence') rows.sort((a, b) => (b.p ?? -1) - (a.p ?? -1));
    const from = Number(q.get('cursor') ?? 0), limit = Math.min(200, Number(q.get('limit') ?? 100));
    return HttpResponse.json({ items: rows.slice(from, from + limit), next_cursor: from + limit < rows.length ? String(from + limit) : null, total: rows.length });
  }),
  http.get('/api/observations/:id', ({ params }) => {
    const o = db.byId.get(String(params.id));
    return o ? HttpResponse.json(o) : notFound();
  }),
  http.get('/api/clusters', () => HttpResponse.json(db.clusters)),
  http.get('/api/clusters/:id', ({ params }) => {
    const c = db.clusters.find((x) => x.id === params.id);
    return c ? HttpResponse.json({ ...c, members: db.observations.filter((o) => o.cluster_id === c.id).map(summary) }) : notFound();
  }),
  http.get('/api/map', () => HttpResponse.json(db.map)),
  http.get('/api/soundscapes', () => HttpResponse.json(db.soundscapes)),
  http.get('/api/soundscapes/:id', ({ params }) => {
    const s = db.soundscapes.find((x) => x.id === params.id);
    return s ? HttpResponse.json(s) : notFound();
  }),
  http.get('/api/inbox', () => HttpResponse.json(db.inbox)),
  http.patch('/api/inbox/:id', async ({ params, request }) => {
    const item = db.inbox.find((x) => x.id === params.id);
    if (!item) return notFound();
    Object.assign(item, (await request.json()) as { status?: InboxStatus; note?: string });
    return HttpResponse.json(item);
  }),
  http.post('/api/feedback', () => HttpResponse.json({ accepted: true })),
  http.get('/api/trends', () => HttpResponse.json(db.trends)),
  http.get('/api/data-health', () => HttpResponse.json(db.health)),
  http.get('/api/ghost', () => HttpResponse.json(db.ghost)),
  http.get('/api/metrics', () => HttpResponse.json(db.metrics)),
  http.post('/api/analyze', async ({ request }) => {
    const sent = (await request.formData()).getAll('file') as File[];
    const name = sent.length === 1 ? sent[0]!.name : '';
    const id = /rain/.test(name) ? db.observations.find((o) => o.fusion.bucket === 'noise' && o.audio)!.id
      : /\.(jpe?g|png|svg)$/i.test(name) ? db.observations.find((o) => o.image && !o.audio && o.fusion.bucket !== 'noise')!.id : HERO_OBS;
    const job = `job_${++jobs}`;
    jobResult.set(job, id);
    return HttpResponse.json({ job });
  }),
  http.get('/api/analyze/:job/events', ({ params }) => {
    const job = String(params.job), enc = new TextEncoder();
    const stream = new ReadableStream({
      async start(ctl) {
        const send = (e: AnalyzeEvent) => ctl.enqueue(enc.encode(`event: stage\ndata: ${JSON.stringify(e)}\n\n`));
        for (const s of analyzeScript) {
          send({ ...s, job, status: 'started' });
          await delay(Math.max(220, s.ms ?? 0));
          send({ ...s, job, status: 'done' });
        }
        send({ job, stage: 'done', status: 'done', observation_id: jobResult.get(job) });
        ctl.close();
      },
    });
    return new HttpResponse(stream, { headers: { 'Content-Type': 'text/event-stream' } });
  }),

  http.get('/media/spec/:f', ({ params }) => { const id = stem(params.f); const s = scene(id); return s ? media(`spec/${id}`, () => spectrogram(synth(s))) : notFound(); }),
  http.get('/media/audio/:f', ({ params }) => { const id = stem(params.f); const s = scene(id); return s ? media(`audio/${id}`, () => wav(synth(s))) : notFound(); }),
  http.get('/media/iso/:f', ({ params }) => { const id = stem(params.f); const s = scene(id); return s ? media(`iso/${id}`, () => wav(synth(s, 0, s.duration, 32000, true))) : notFound(); }),
  http.get('/media/attr/:f', ({ params }) => { const id = stem(params.f); const s = scene(id); return s ? media(`attr/${id}`, () => attribution(s.duration, s.calls.map((c) => regionOf(c)))) : notFound(); }),
  http.get('/media/tile/:f', ({ params }) => {
    const [, id, n] = stem(params.f).match(/^(.*)_(\d+)$/) ?? [];
    const s = id ? scene(id) : undefined;
    return s ? media(`tile/${id}_${n}`, () => spectrogram(synth(s, Number(n) * 10, Number(n) * 10 + 10))) : notFound();
  }),
  http.get('/media/ref/:f', ({ params }) => {
    const key = stem(params.f);
    if (String(params.f).endsWith('.wav')) return media(`ref/${key}`, () => wav(synth(refScene(key))));
    const g = byKey.get(key)?.group;
    return media(`refimg/${key}`, () => svg(frame(key.length * 13 + 3, g && g !== 'insect' ? g : 'insect', false)));
  }),
  http.get('/media/refspec/:f', ({ params }) => { const key = stem(params.f); return media(`refspec/${key}`, () => spectrogram(synth(refScene(key)))); }),
  http.get('/media/img/:f', ({ params }) => {
    const id = stem(params.f), f = db.frames.get(id);
    return f ? media(`img/${id}`, () => svg(frame(f.seed, f.shape, f.ir))) : notFound();
  }),
];
