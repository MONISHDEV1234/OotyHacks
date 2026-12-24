import { useQueryClient } from '@tanstack/react-query';
import { ArrowRight, AudioLines, CloudRain, Moon, Upload } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { BucketBadge, ClosestKnown, Confidence, PriorityPill } from '@/components/evidence/badges';
import { Seal } from '@/components/evidence/Seal';
import { Card, PageTitle } from '@/components/ui/layout';
import { api } from '@/lib/api';
import { reducedMotion, useApi } from '@/lib/hooks';
import { OFFLINE } from '@/lib/offline';
import { pct } from '@/lib/format';
import type { AnalyzeEvent, Metrics, Observation, Overview, Stage } from '@/lib/types';
import { FilePreview } from './FilePreview';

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
  const { data: answer, isFetching } = useApi<Observation>(`/observations/${result}`, !!result);
  const cache = useQueryClient();
  const started = useRef(0);
  const [took, setTook] = useState(0);
  useEffect(() => {
    if (state !== 'running') return;
    const id = window.setInterval(() => setTook(performance.now() - started.current), 100);
    return () => { window.clearInterval(id); setTook(performance.now() - started.current); };
  }, [state]);
  const finished = STAGES.filter((s) => events[s]?.status === 'done').length;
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
    setResult(undefined); setEvents({}); setState((s) => (s === 'running' ? s : 'idle'));
    setFiles((old) => [...old.filter((o) => !list.some((f) => AUDIO.test(f.name) === AUDIO.test(o.name))), ...list]);
  };

  const run = async (selected: File[]) => {
    if (!selected.length) return;
    if (state === 'running') return setError(t('analyze.queued'));
    setError(''); setEvents({}); setResult(undefined); setTook(0); setState('running');
    started.current = performance.now();
    abort.current = new AbortController();
    try {
      const body = new FormData(form.current!);
      selected.forEach((f) => body.append('file', f));
      let id = '';
      const { job } = await api.upload<{ job: string }>('/analyze', body);
      await api.events<AnalyzeEvent>(`/analyze/${job}/events`, (e) => {
        if (e.status === 'error') throw new Error(e.detail ?? e.stage);
        // the answer came first; now its text is ready: read it again before showing it
        if (e.stage === 'explanation' && e.status === 'done') void cache.invalidateQueries({ queryKey: [`/observations/${id}`] });
        setEvents((x) => ({ ...x, [e.stage]: e }));
        if (e.observation_id) setResult(id = e.observation_id);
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
              className={`grid-paper flex cursor-pointer flex-col items-center justify-center gap-2 rounded-card border-2 border-dashed px-4 text-center transition-all duration-300 focus-within:border-brand-700 hover:border-brand-700/50 ${files.length ? 'min-h-24' : 'min-h-52'} ${drag ? 'scale-[1.01] border-brand-700 bg-mist' : 'border-axis'}`}>
              <Upload size={files.length ? 18 : 24} className={`transition-transform duration-200 ${drag ? '-translate-y-1 text-brand-700' : ''}`} aria-hidden />
              <span className="font-medium">{t(drag ? 'analyze.release' : files.length ? 'analyze.more' : 'analyze.drop')}</span>
              <span className="text-xs text-ink-2">{t('analyze.limits')}</span>
              <input type="file" multiple accept=".wav,.ogg,.mp3,.flac,.jpg,.jpeg,.png" className="sr-only" onChange={(e) => { void add([...(e.target.files ?? [])]); e.target.value = ''; }} />
            </label>
            {files.length > 0 && (
              <ul className={`mt-3 grid gap-3 ${files.length > 1 ? 'sm:grid-cols-2' : ''}`}>
                {files.map((f) => (
                  <FilePreview key={`${f.name}-${f.size}-${f.lastModified}`} file={f} audio={AUDIO.test(f.name)} reading={state === 'running'} found={AUDIO.test(f.name) ? undefined : answer?.image}
                    onRemove={state === 'running' ? undefined : () => { setFiles((x) => x.filter((o) => o !== f)); setResult(undefined); setEvents({}); setState('idle'); }} />
                ))}
              </ul>
            )}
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
        </div>

        <div className="space-y-4">
          {answer && <Result o={answer} writing={state === 'running' && (events.explanation?.status === 'started' || isFetching)} />}
          <Card i={1} tag={t('analyze.pipeline')} aside={(state !== 'idle' || finished > 0) && <span className="tabular-nums text-ink-2">{t('analyze.progress', { n: finished, all: STAGES.length, s: (took / 1000).toFixed(1) })}</span>}>
            <ol aria-live="polite">
              {STAGES.map((stage, i) => {
                const e = events[stage];
                const done = e?.status === 'done', on = e?.status === 'started';
                return (
                  <li key={stage} className={`relative flex gap-3 transition-[padding] duration-300 ${answer ? 'pb-2' : 'pb-4'}`}>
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
    </div>
  );
}

/** The answer, at the top of the page as soon as it is ready. */
function Result({ o, writing }: { o: Observation; writing: boolean }) {
  const { t, i18n } = useTranslation();
  const m = useApi<Metrics>('/metrics').data;
  const box = useRef<HTMLDivElement>(null);
  // braces matter: newer browsers return a promise here, and an effect must not return one
  useEffect(() => { void box.current?.scrollIntoView({ block: 'nearest', behavior: reducedMotion() ? 'auto' : 'smooth' }); }, []);
  const f = o.fusion, top = f.top[0], threshold = 1 - (m?.thresholds.tau_novel ?? 0.62);
  return (
    <div ref={box} className="scroll-mt-20">
      <Card title={t('analyze.result')} aside={<span className="flex items-center gap-2"><PriorityPill score={o.priority?.score} /><BucketBadge bucket={f.bucket} /></span>}>
        <div className="flex flex-wrap items-center gap-5">
          <Seal fusion={f} threshold={threshold} />
          <div className="min-w-0 flex-1 basis-56">
            <h3 className="text-[1.75rem] font-semibold leading-tight tracking-[-0.03em]">{f.bucket === 'known' && top ? top.species.common : t(`headline.${f.bucket}`)}</h3>
            {f.bucket === 'known' && top && <p className="mt-1"><i className="mr-2 text-ink-2">{top.species.scientific}</i><Confidence p={top.p} set={f.prediction_set} names={Object.fromEntries(f.top.map((s) => [s.species.key, s.species.common]))} /></p>}
            {f.bucket === 'ambiguous' && f.top.length > 1 && <p className="mt-1">{t('obs.candidates', { a: f.top[0]!.species.common, b: f.top[1]!.species.common })}</p>}
            {writing
              ? <p className="mt-2 animate-pulse text-ink-2" role="status">{t('analyze.writing')}</p>
              : <><p className="mt-2 text-ink-2">{(i18n.language === 'ta' && o.explanation.ta) || o.explanation.en}</p>
                <p className="tag mt-1">{t(`obs.by.${o.explanation.source}`)}</p></>}
          </div>
        </div>
        {f.closest_known && <div className="mt-4"><ClosestKnown species={f.closest_known.species} similarity={f.closest_known.similarity} threshold={threshold} /></div>}
        {o.audio && o.image && (
          <ul className="mt-4 space-y-2 border-t border-hairline pt-3">
            {([['audio', o.audio], ['image', o.image]] as const).map(([k, x]) => (
              <li key={k} className="flex flex-wrap gap-x-2">
                <span className="font-medium">{t(`modality.${k}`)}:</span>
                <span>{x.top[0] ? t('analyze.leansTo', { name: x.top[0].species.common, p: pct(x.top[0].p) }) : t('headline.noise')}</span>
                <span className="ml-auto font-mono text-xs text-ink-2">{t('analyze.weight', { w: x.weight.toFixed(2) })}</span>
              </li>
            ))}
          </ul>
        )}
        <Link className="btn btn-primary group mt-4" to={`/obs/${o.id}`} viewTransition>{t('discover.open')}<ArrowRight size={15} className="transition-transform duration-200 group-hover:translate-x-0.5" aria-hidden /></Link>
      </Card>
    </div>
  );
}
