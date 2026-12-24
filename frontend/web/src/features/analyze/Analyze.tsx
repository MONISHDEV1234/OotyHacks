import { AudioLines, Camera, CloudRain, Moon, Upload, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { BucketBadge, ClosestKnown, Confidence, PriorityPill } from '@/components/evidence/badges';
import { Card, PageTitle } from '@/components/ui/layout';
import { api } from '@/lib/api';
import { useApi } from '@/lib/hooks';
import { OFFLINE } from '@/lib/offline';
import { pct } from '@/lib/format';
import type { AnalyzeEvent, Metrics, Observation, Overview, Stage } from '@/lib/types';

const STAGES: Stage[] = ['received', 'quality', 'noise_gate', 'embeddings', 'open_set', 'fusion', 'ecology', 'taxonomy', 'explanation'];
const AUDIO = /\.(wav|ogg|mp3|flac)$/i, IMAGE = /\.(jpe?g|png)$/i;
const SAMPLES = [['dawn', 'dawn_chorus.wav', AudioLines], ['night', 'blurry_night.jpg', Moon], ['rain', 'rain_only.wav', CloudRain]] as const;

const audioSeconds = (file: File) => new Promise<number>((resolve) => {
  const a = new Audio(), url = URL.createObjectURL(file);
  const done = (v: number) => { URL.revokeObjectURL(url); resolve(v); };
  a.onloadedmetadata = () => done(a.duration);
  a.onerror = () => done(Number.NaN);
  a.src = url;
});

export default function Analyze() {
  const { t } = useTranslation();
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState('');
  const [drag, setDrag] = useState(false);
  const [events, setEvents] = useState<Partial<Record<Stage, AnalyzeEvent>>>({});
  const [state, setState] = useState<'idle' | 'running' | 'done' | 'failed'>('idle');
  const [result, setResult] = useState<string>();
  const form = useRef<HTMLFormElement>(null);
  const abort = useRef<AbortController>(null);
  const sites = useApi<Overview>('/overview');
  useEffect(() => () => abort.current?.abort(), []);

  const add = async (list: File[]) => {
    setError('');
    for (const f of list) {
      const audio = AUDIO.test(f.name), image = IMAGE.test(f.name);
      if (!audio && !image) return setError(t('analyze.errType', { name: f.name }));
      if (image && f.size > 10 * 1024 * 1024) return setError(t('analyze.errSize'));
      if (audio && (await audioSeconds(f)) > 60) return setError(t('analyze.errLength'));
    }
    // at most one audio and one image per job
    setFiles((old) => [...old.filter((o) => !list.some((f) => AUDIO.test(f.name) === AUDIO.test(o.name))), ...list]);
  };

  const run = async (selected: File[]) => {
    if (!selected.length) return;
    if (state === 'running') return setError(t('analyze.queued'));
    setError(''); setEvents({}); setResult(undefined); setState('running');
    abort.current = new AbortController();
    try {
      const body = new FormData(form.current!);
      selected.forEach((f) => body.append('file', f));
      const { job } = await api.upload<{ job: string }>('/analyze', body);
      await api.events<AnalyzeEvent>(`/analyze/${job}/events`, (e) => {
        if (e.status === 'error') throw new Error(e.detail ?? e.stage);
        setEvents((x) => ({ ...x, [e.stage]: e }));
        if (e.observation_id) setResult(e.observation_id);
      }, abort.current.signal);
      setState('done');
    } catch (e) {
      setError((e as Error).message);
      setState('failed');
    }
  };

  return (
    <div>
      <PageTitle tag={t('analyze.tag')} title={t('nav.analyze')} sub={t('analyze.sub')} />
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-4">
          <Card tag={t('analyze.input')}>
            <label onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
              onDrop={(e) => { e.preventDefault(); setDrag(false); void add([...e.dataTransfer.files]); }}
              className={`grid-paper flex min-h-44 cursor-pointer flex-col items-center justify-center gap-2 rounded-card border-2 border-dashed text-center transition-all duration-200 ${drag ? 'scale-[1.01] border-brand-700 bg-mist' : 'border-axis'}`}>
              <Upload className={drag ? 'animate-bounce' : ''} aria-hidden />
              <span className="font-medium">{t('analyze.drop')}</span>
              <span className="text-xs text-ink-2">{t('analyze.limits')}</span>
              <input type="file" multiple accept=".wav,.ogg,.mp3,.flac,.jpg,.jpeg,.png" className="sr-only" onChange={(e) => { void add([...(e.target.files ?? [])]); e.target.value = ''; }} />
            </label>
            <ul className="mt-2 space-y-1">
              {files.map((f) => (
                <li key={f.name} className="rise flex items-center gap-2 rounded-control border border-hairline px-2 py-1 font-mono text-xs">
                  {AUDIO.test(f.name) ? <AudioLines size={13} /> : <Camera size={13} />}<span className="flex-1 truncate">{f.name}</span>
                  <button onClick={() => setFiles((x) => x.filter((o) => o !== f))} aria-label={t('player.close')}><X size={13} /></button>
                </li>
              ))}
            </ul>
            <form ref={form} className="mt-3 grid gap-2 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); void run(files); }}>
              <select name="site_id" className="field" aria-label={t('feed.site')}><option value="">{t('analyze.noSite')}</option>{sites.data?.sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>
              <input name="recorded_at" type="datetime-local" className="field" aria-label={t('analyze.time')} />
              <input name="lat" type="number" step="any" min={-90} max={90} className="field" placeholder={t('analyze.lat')} aria-label={t('analyze.lat')} />
              <input name="lon" type="number" step="any" min={-180} max={180} className="field" placeholder={t('analyze.lon')} aria-label={t('analyze.lon')} />
              <p className="text-xs text-ink-2 sm:col-span-2">{t('analyze.placeHelp')}</p>
              <button className="btn btn-primary justify-center sm:col-span-2" disabled={OFFLINE || !files.length || state === 'running'}>{state === 'running' ? t('analyze.running') : t('analyze.run')}</button>
            </form>
            {import.meta.env.VITE_MOCKS === '1' && (
              <div className="mt-3">
                <p className="tag mb-1">{t('analyze.samples')}</p>
                <div className="flex flex-wrap gap-2">
                  {SAMPLES.map(([key, name, Icon]) => <button key={key} className="btn" disabled={state === 'running'} onClick={() => { const f = [new File([new Uint8Array(8)], name)]; setFiles(f); void run(f); }}><Icon size={14} />{t(`analyze.sample.${key}`)}</button>)}
                </div>
              </div>
            )}
            {OFFLINE && <p className="mt-2 text-sm text-status-warning">{t('offline.action')}</p>}
            {error && <p role="alert" className="mt-2 rounded-control border border-status-critical px-2 py-1">{error}</p>}
          </Card>
          {result && <Result id={result} />}
        </div>

        <Card i={1} tag={t('analyze.pipeline')}>
          <ol aria-live="polite">
            {STAGES.map((stage, i) => {
              const e = events[stage];
              const done = e?.status === 'done', on = e?.status === 'started';
              return (
                <li key={stage} className="relative flex gap-3 pb-4">
                  {i < STAGES.length - 1 && <span className="absolute left-[11px] top-6 h-full w-0.5 bg-hairline"><span className="block w-full bg-brand-700 transition-[height] duration-300" style={{ height: done ? '100%' : '0%' }} /></span>}
                  <span className={`z-10 grid size-6 shrink-0 place-items-center rounded-full border-2 font-mono text-[10px] transition-colors duration-200 ${done ? 'border-brand-700 bg-brand-700 text-plane' : on ? 'border-brand-700 bg-surface-1' : 'border-hairline bg-surface-1 text-ink-2'}`}
                    style={on ? { animation: 'ping-ring 1s ease-out infinite' } : undefined}>{i + 1}</span>
                  <span className="flex-1">
                    <span className={`block ${done || on ? 'font-medium' : 'text-ink-2'}`}>{t(`stage.${stage}`)}</span>
                    {e?.detail && <span className="block text-xs text-ink-2">{e.detail}</span>}
                  </span>
                  <span className="font-mono text-xs text-ink-2">{done && e.ms !== undefined ? `${e.ms} ms` : on ? '…' : ''}</span>
                </li>
              );
            })}
          </ol>
        </Card>
      </div>
    </div>
  );
}

function Result({ id }: { id: string }) {
  const { t } = useTranslation();
  const q = useApi<Observation>(`/observations/${id}`);
  const m = useApi<Metrics>('/metrics');
  const o = q.data;
  if (!o) return null;
  const f = o.fusion, top = f.top[0];
  return (
    <Card tag={t('analyze.result')}>
      <div className="flex flex-wrap items-center gap-3">
        <span className="stamp inline-block"><BucketBadge bucket={f.bucket} size="lg" /></span>
        <PriorityPill score={o.priority?.score} />
        <Link className="btn btn-primary ml-auto" to={`/obs/${id}`} viewTransition>{t('discover.open')} →</Link>
      </div>
      {f.bucket === 'known' && top && <p className="mt-3 flex flex-wrap items-center gap-2"><span className="text-xl font-semibold">{top.species.common}</span><Confidence p={top.p} set={f.prediction_set} /></p>}
      <p className="mt-2">{t(`reason.${f.reason}`)}</p>
      {f.closest_known && <ClosestKnown species={f.closest_known.species} similarity={f.closest_known.similarity} threshold={m.data?.thresholds.tau_novel ?? 0.62} />}
      {f.bucket === 'ambiguous' && f.top.length > 1 && <p>{t('obs.candidates', { a: f.top[0]!.species.common, b: f.top[1]!.species.common })}</p>}
      {o.audio && o.image && (
        <ul className="mt-3 space-y-1 border-t border-hairline pt-2 text-sm">
          {([['audio', o.audio], ['image', o.image]] as const).map(([k, x]) => (
            <li key={k} className="flex flex-wrap gap-x-2">
              <span className="font-medium">{t(`modality.${k}`)}:</span>
              <span>{x.top[0] ? t('analyze.leansTo', { name: x.top[0].species.common, p: pct(x.top[0].p) }) : t('headline.noise')}</span>
              <span className="font-mono text-xs text-ink-2">{t('analyze.weight', { w: x.weight.toFixed(2) })}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
