import { AudioLines, Check, Flag, Inbox, Pause, Play, VolumeX } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams, useSearchParams } from 'react-router';
import { BucketBadge, ClosestKnown, Confidence, ConflictMeter, MissingModality, PriorityPill, WeightBar } from '@/components/evidence/badges';
import { ImageWithBoxes } from '@/components/evidence/ImageWithBoxes';
import { Seal } from '@/components/evidence/Seal';
import { Card } from '@/components/ui/layout';
import { EmptyState, ErrorBoundary, PanelError, Skeleton } from '@/components/ui/states';
import { api, ApiError } from '@/lib/api';
import { date, metres, pct, sim, siteName, time } from '@/lib/format';
import { useApi } from '@/lib/hooks';
import { usePlayer } from '@/lib/player';
import type { Bucket, Metrics, ModalityOpinion, Observation as Obs, Species } from '@/lib/types';
import { AudioPanel } from './AudioPanel';
import { AnimalStage, StageCaption } from '@/components/stage/AnimalStage';
import { BUCKET } from '@/lib/buckets';
import { subjectFor } from '@/three/bodyplan';
import { WhatIf } from './WhatIf';

export default function Observation() {
  const { id = '' } = useParams();
  const { t } = useTranslation();
  const q = useApi<Obs>(`/observations/${id}`);
  const m = useApi<Metrics>('/metrics');
  if (q.error) {
    return q.error instanceof ApiError && q.error.status === 404
      ? <><EmptyState title={t('obs.notFound')} hint={id} /><Link className="btn mt-3" to="/feed">← {t('nav.feed')}</Link></>
      : <PanelError message={q.error.message} onRetry={() => void q.refetch()} />;
  }
  if (!q.data || !m.data) return <div className="grid gap-4 lg:grid-cols-12"><Skeleton className="h-96 lg:col-span-8" /><Skeleton className="h-96 lg:col-span-4" /></div>;
  return <Board key={id} o={q.data} m={m.data} />;
}

function Board({ o, m }: { o: Obs; m: Metrics }) {
  const { t, i18n } = useTranslation();
  const [params] = useSearchParams();
  const [region, setRegion] = useState<number | null>(null);
  const [box, setBox] = useState<number | null>(null);
  const [heat, setHeat] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [lang, setLang] = useState<'en' | 'ta'>(i18n.language === 'ta' ? 'ta' : 'en');
  useEffect(() => setLang(i18n.language === 'ta' ? 'ta' : 'en'), [i18n.language]);
  useEffect(() => { if (!toast) return; const h = setTimeout(() => setToast(null), 3500); return () => clearTimeout(h); }, [toast]);
  const f = o.fusion;

  const feedback = (action: 'confirm' | 'noise') => api.post('/feedback', { obs_id: o.id, action }).then(() => setToast(t('obs.saved'))).catch((e: Error) => setToast(e.message));
  const show = (kind: string, ref: string) => {
    const audio = kind === 'audio_region';
    (audio ? setRegion : setBox)(Number(ref));
    const el = document.getElementById(audio ? 'audio-panel' : 'image-panel');
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    el?.classList.remove('pulse-hi'); void el?.offsetWidth; el?.classList.add('pulse-hi');
  };

  return (
    <div>
      <header className="rise mb-6 mt-2 flex flex-wrap items-center gap-x-5 gap-y-4 border-b border-hairline pb-5">
        <div className="min-w-0">
          <h1 className="text-[2rem] font-semibold leading-none tracking-[-0.03em]">
            {f.bucket === 'known' && f.top[0] ? <>{f.top[0].species.common} <i className="text-xl font-normal tracking-normal text-ink-2">{f.top[0].species.scientific}</i></> : t(`headline.${f.bucket}`)}
          </h1>
          <p className="mt-2.5 text-ink-2"><span className="font-mono text-xs text-ink-1">{o.id}</span> · {siteName(o.site_id)} · {date(o.recorded_at)}, {time(o.recorded_at)} IST{o.site_id === 'site_upload' ? null : o.location_blur_m === undefined ? ` · ${metres(o.elevation_m)}` : ` · ${t('obs.blurred', { km: Math.round(o.location_blur_m / 1000) })}`}</p>
        </div>
        <span key={f.bucket} className="stamp inline-block"><BucketBadge bucket={f.bucket} size="lg" /></span>
        <PriorityPill score={o.priority?.score} />
        <div className="ml-auto flex flex-wrap gap-2">
          <button className="btn" onClick={() => void feedback('confirm')}><Check size={14} />{t('obs.confirm')}</button>
          <button className="btn" onClick={() => void feedback('noise')}><VolumeX size={14} />{t('obs.noise')}</button>
          <Link className="btn" to="/inbox" viewTransition><Inbox size={14} />{t('nav.inbox')}</Link>
        </div>
      </header>
      {toast && <p role="status" className="card rise fixed right-4 top-16 z-40 px-4 py-2">{toast}</p>}

      <div className="grid gap-4 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-8">
          <ErrorBoundary><Stage o={o} /></ErrorBoundary>
          {o.audio && (
            <ErrorBoundary>
              <div id="audio-panel"><Card tag={t('obs.tagAudio')} title={t('obs.audio')} story="spectrogram"><AudioPanel a={o.audio} id={o.id} highlight={region} onHighlight={setRegion} /></Card></div>
            </ErrorBoundary>
          )}
          {o.image && (
            <ErrorBoundary>
              <div id="image-panel">
                <Card i={1} tag={t('obs.tagImage')} title={t('obs.image')} aside={o.image.heatmap_url && <button className={`btn ${heat ? 'btn-on' : ''}`} aria-pressed={heat} onClick={() => setHeat((v) => !v)}>{t('image.heat')}</button>}>
                  <div style={{ viewTransitionName: 'hero-media' }}><ImageWithBoxes image={o.image} heatmap={heat} highlight={box} /></div>
                  <p className="mt-2 flex flex-wrap gap-2 font-mono text-xs text-ink-2">
                    <span>blur {sim(o.image.quality_detail.blur)}</span><span>· {t('image.brightness')} {sim(o.image.quality_detail.brightness)}</span>
                    <span>· {o.image.quality_detail.ir ? 'IR' : 'RGB'}</span><span>· {t('image.occlusion')} {sim(o.image.quality_detail.occlusion)}</span>
                  </p>
                </Card>
              </div>
            </ErrorBoundary>
          )}
          {o.references.length > 0 && <References o={o} />}
          {(['audio', 'image'] as const).filter((k) => !o[k]).map((k) => <MissingModality key={k} modality={k} />)}
        </div>

        <aside className="space-y-4 lg:col-span-4">
          <Card i={1} tag={t('obs.tagDecision')} story="decision-card">
            <Decision o={o} threshold={1 - m.thresholds.tau_novel} />
          </Card>
          {(o.audio || o.image) && <ErrorBoundary><WhatIf o={o} m={m} key={params.get('whatif') ?? ''} /></ErrorBoundary>}
          {([['audio', o.audio], ['image', o.image]] as const).map(([name, mod], i) => mod && <Modality key={name} name={name} mod={mod} i={i + 2} bucket={f.bucket} />)}
          {o.audio && o.image && <Card i={4} tag={t('conflict.title')}><ConflictMeter value={f.conflict} threshold={m.thresholds.tau_conflict} /></Card>}
          <Ecology o={o} />
          {o.taxonomy_placement && (
            <Card i={6} tag={t('obs.tagTaxonomy')} title={`${o.taxonomy_placement.family}${o.taxonomy_placement.genus ? ` · ${o.taxonomy_placement.genus}?` : ''}`} aside={<span className="tag">{o.taxonomy_placement.source}</span>}>
              <WeightBar label={t('obs.family')} value={o.taxonomy_placement.family_p} />
              {o.taxonomy_placement.genus_p !== undefined && <WeightBar label={t('obs.genus')} value={o.taxonomy_placement.genus_p} />}
              <p className="mt-2 flex flex-wrap gap-1.5">{Object.entries(o.taxonomy_placement.traits ?? {}).map(([k, v]) => <span key={k} className="rounded-full border border-hairline bg-plane px-2 py-0.5 text-xs">{k}: {v.value} <span className="font-mono text-ink-2">{pct(v.p)}</span></span>)}</p>
            </Card>
          )}
          <Card i={7} tag={t('obs.tagExplain')} story="explanation" aside={<button className="btn" onClick={() => setLang(lang === 'en' ? 'ta' : 'en')}>{lang === 'en' ? 'தமிழ்' : 'EN'}</button>}>
            <p className="text-base leading-relaxed" lang={lang}>{(lang === 'ta' && o.explanation.ta) || o.explanation.en}</p>
            <p className="mt-2 flex flex-wrap gap-1.5">{o.explanation.evidence.map((e) => <button key={e.kind + e.ref} className="btn !py-0.5 text-xs" onClick={() => show(e.kind, e.ref)}>↖ {e.label}</button>)}</p>
            <p className="tag mt-2">{o.explanation.source === 'adaption' ? t('obs.byAdaption') : t('obs.byTemplate')}</p>
          </Card>
        </aside>
      </div>
    </div>
  );
}

function Decision({ o, threshold }: { o: Obs; threshold: number }) {
  const { t } = useTranslation();
  const f = o.fusion;
  const top = f.top[0];
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-4 pb-1">
        <Seal fusion={f} id={o.id} threshold={threshold} />
        <div className="min-w-0 space-y-1.5">
          <h2 className="text-xl font-semibold leading-tight tracking-[-0.02em]">{f.bucket === 'known' && top ? top.species.common : t(`headline.${f.bucket}`)}</h2>
          {f.bucket === 'known' && top && <p><Confidence p={top.p} set={f.prediction_set} names={Object.fromEntries(f.top.map((s) => [s.species.key, s.species.common]))} /></p>}
          <p className="text-ink-2">{t(`reason.${f.reason}`)}</p>
        </div>
      </div>
      {f.closest_known && <ClosestKnown species={f.closest_known.species} similarity={f.closest_known.similarity} threshold={threshold} />}
      {f.bucket === 'ambiguous' && f.top.length > 1 && <p>{t('obs.candidates', { a: f.top[0]!.species.common, b: f.top[1]!.species.common })}</p>}
      {f.would_resolve && <p className="text-ink-2">{t('obs.resolve')}: {f.would_resolve.map((r) => t(`resolve.${r}`)).join(' · ')}</p>}
      {f.co_occurrence_hint && <p className="text-ink-2">{t('obs.cooccur')}</p>}
      {o.cluster_id && <Link className="btn" to={`/discover/${o.cluster_id}`} viewTransition>{t('obs.cluster', { id: o.cluster_id })} →</Link>}
    </div>
  );
}

function Modality({ name, mod, i, bucket }: { name: 'audio' | 'image'; mod: ModalityOpinion; i: number; bucket: Bucket }) {
  const { t } = useTranslation();
  const named = bucket === 'known'; // otherwise a species only appears as a candidate or as not-a-match (doc 03 §5)
  return (
    <Card i={i} tag={t(`modality.${name}`)} title={`${t(`modality.${name}`)} · ${named ? t('obs.modTop') : bucket === 'unfamiliar' ? t('obs.modNear') : t('obs.modCandidates')}`}>
      <ul className="mb-3 space-y-1.5">
        {mod.top.map((s, k) => (
          <li key={s.species.key}>
            <p className="flex justify-between gap-2"><span className="truncate">{named ? s.species.common : t('obs.candidate', { n: k + 1, name: s.species.common })}</span><Confidence p={s.p} /></p>
            <span className="block h-1.5 rounded-full bg-hairline"><span className="grow-x block h-full rounded-full bg-brand-700" style={{ width: pct(s.p), ['--i' as string]: k }} /></span>
          </li>
        ))}
        {!mod.top.length && <li className="text-ink-2">{t('headline.noise')}</li>}
      </ul>
    </Card>
  );
}

function Ecology({ o }: { o: Obs }) {
  const { t } = useTranslation();
  const e = o.ecology;
  const [lo, hi] = e.species_elev_range_m ?? [0, 0];
  const x = (m: number) => `${Math.min(100, Math.max(0, (m / 2700) * 100))}%`;
  if (o.site_id === 'site_upload') return <Card i={5} tag={t('obs.tagEcology')} title={t('obs.noPlace')}><p className="text-ink-2">{t('obs.noPlaceHint')}</p></Card>;
  const iucn: Species['iucn'] = o.fusion.top[0]?.species.iucn ?? o.fusion.closest_known?.species.iucn;
  return (
    <Card i={5} tag={t('obs.tagEcology')} title={t('obs.plausibility', { p: pct(e.plausibility) })} aside={iucn && <span className="rounded border border-ink-1 px-1.5 font-mono text-xs">IUCN {iucn}</span>}>
      {e.species_elev_range_m && (
        <>
          <div className="relative h-6">
            <div className="absolute inset-x-0 top-2.5 h-1 rounded bg-hairline" />
            <div className="grow-x absolute top-1.5 h-3 rounded bg-brand-700/35" style={{ left: x(lo), width: `calc(${x(hi)} - ${x(lo)})` }} />
            <div className="absolute top-0 h-6 w-0.5 bg-ink-1" style={{ left: x(e.elevation_m) }} />
          </div>
          <p className="font-mono text-xs text-ink-2">{t('obs.elev', { here: metres(e.elevation_m), lo: metres(lo), hi: metres(hi) })}</p>
        </>
      )}
      <p className="mt-2">{t('obs.records', { n: e.nearby_records })}{e.month_prior !== undefined && ` · ${t('obs.month', { p: pct(e.month_prior) })}`}</p>
      {e.flags.map((fl) => <p key={fl} className="mt-1 flex items-center gap-1.5 rounded-control border border-status-warning px-2 py-1"><Flag size={13} className="shrink-0" aria-hidden />{t(`flag.${fl}`)}</p>)}
      <p className="tag mt-2">{t('obs.flagOnly')}</p>
    </Card>
  );
}

function References({ o }: { o: Obs }) {
  const { t } = useTranslation();
  const toggle = usePlayer((s) => s.toggle);
  return (
    <Card i={2} tag={t('obs.tagRefs')} title={t('obs.refs')}>
      <ul className="grid gap-3 sm:grid-cols-3">
        {o.references.map((r, i) => (
          <li key={r.species.key + i} className="rounded-control border border-hairline p-2">
            {r.thumb_url || r.kind === 'image'
              ? <img src={r.thumb_url ?? r.url} alt="" loading="lazy" className="h-20 w-full rounded-control bg-media object-cover" />
              : <span className="flex h-20 w-full items-center justify-center rounded-control bg-plane text-ink-2"><AudioLines size={22} /></span>}
            <p className="mt-1 truncate font-medium">{r.species.common}</p>
            <p className="flex items-center justify-between font-mono text-xs text-ink-2">
              sim {sim(r.similarity)}
              {r.kind === 'audio' && <button className="btn !p-1" aria-label={t('player.play')} onClick={() => void toggle(r.url, r.species.common)}><Play size={12} /></button>}
            </p>
          </li>
        ))}
      </ul>
    </Card>
  );
}

/** The animal (or, for unfamiliar and ambiguous sounds, a grey group shape) moving with this observation's audio. */
function Stage({ o }: { o: Obs }) {
  const { t } = useTranslation();
  const p = usePlayer();
  const f = o.fusion;
  const species = f.bucket === 'known' ? f.top[0]?.species : f.bucket === 'unfamiliar' ? f.closest_known?.species : f.top[0]?.species;
  const subject = useMemo(() => subjectFor(f.bucket, BUCKET[f.bucket].light, species, o.taxonomy_placement), [f.bucket, species, o.taxonomy_placement]);
  const a = o.audio;
  const urls = a ? [a.clip_url, ...(a.isolated_url ? [a.isolated_url] : [])] : [];
  const mine = !!p.url && urls.includes(p.url);
  return (
    <section className="card overflow-hidden" data-story="stage">
      <AnimalStage subject={subject} urls={urls} className="h-[400px]">
        <div className="absolute left-5 top-4"><StageCaption bucket={f.bucket} species={species} tax={o.taxonomy_placement} subject={subject} titled={false} /></div>
        <div className="absolute bottom-3 left-5 flex items-center gap-3">
          {a ? (
            <button className="btn btn-primary" onClick={() => void p.toggle(p.url && urls.includes(p.url) ? p.url : a.clip_url, o.id)}>
              {mine && p.playing ? <Pause size={14} /> : <Play size={14} />}{mine && p.playing ? t('stage.pause') : t('stage.listen')}
            </button>
          ) : <span className="text-ink-2">{t('stage.noAudio')}</span>}
          {mine && p.playing && <span className="flex items-center gap-1.5 text-xs text-brand-700"><span className="size-1.5 animate-pulse rounded-full bg-brand-700" />{t('stage.now')}</span>}
        </div>
      </AnimalStage>
    </section>
  );
}
