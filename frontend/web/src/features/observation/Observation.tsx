import { ArrowLeft, ArrowRight, ArrowUpLeft, AudioLines, Camera, Check, Flag, Pause, Play, VolumeX } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams, useSearchParams } from 'react-router';
import { BucketBadge, ClosestKnown, Confidence, ConflictMeter, MissingModality, PriorityPill, WeightBar } from '@/components/evidence/badges';
import { ImageWithBoxes } from '@/components/evidence/ImageWithBoxes';
import { Seal } from '@/components/evidence/Seal';
import { Card, HEADING } from '@/components/ui/layout';
import { EmptyState, ErrorBoundary, PanelError, Skeleton } from '@/components/ui/states';
import { api, ApiError } from '@/lib/api';
import { date, metres, pct, sim, siteName, time } from '@/lib/format';
import { useApi } from '@/lib/hooks';
import { usePlayer } from '@/lib/player';
import type { Bucket, Metrics, ModalityOpinion, Observation as Obs, Overview, Species, TaxonomyPlacement } from '@/lib/types';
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
      ? <div className="mx-auto max-w-xl pt-24 text-center"><EmptyState title={t('obs.notFound')} hint={id} /><Link className="btn btn-lg mt-6" to="/feed"><ArrowLeft size={16} aria-hidden />{t('nav.feed')}</Link></div>
      : <PanelError message={q.error.message} onRetry={() => void q.refetch()} />;
  }
  if (!q.data || !m.data) return <div className="grid gap-4 pt-52 lg:grid-cols-12"><Skeleton className="h-[27rem] lg:col-span-8" /><Skeleton className="h-[27rem] lg:col-span-4" /></div>;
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
  // with only one source the left column is short, so place and family move there
  const single = !o.audio || !o.image;
  const place = (
    <>
      <Ecology o={o} />
      {o.taxonomy_placement && <Placement tax={o.taxonomy_placement} />}
    </>
  );
  const site = useApi<Overview>('/overview').data?.sites.find((x) => x.id === o.site_id)?.name;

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
      {/* the page takes on the colour of its answer, faintly, behind the title */}
      <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[26rem]" style={{ background: `radial-gradient(52rem 24rem at 14% 0, color-mix(in oklab, ${BUCKET[f.bucket].light} 20%, transparent), transparent)` }} />
      <header className="rise mb-8 pt-8 lg:pt-10">
        <Link to="/feed" viewTransition className="press group inline-flex items-center gap-1.5 text-ink-2 hover:text-ink-1"><ArrowLeft size={16} aria-hidden className="transition-transform duration-200 group-hover:-translate-x-0.5" />{t('nav.feed')}</Link>
        <div className="mt-4 flex flex-wrap items-end justify-between gap-x-10 gap-y-5">
          <div className="min-w-0">
            <span key={f.bucket} className="stamp inline-block"><BucketBadge bucket={f.bucket} /></span>
            <h1 className={`${HEADING} mt-3`}>
              {f.bucket === 'known' && f.top[0] ? <>{f.top[0].species.common} <i className="text-[.6em] text-ink-2">{f.top[0].species.scientific}</i></> : t(`headline.${f.bucket}`)}
            </h1>
            <p className="mt-2 text-base text-ink-2">{site ?? siteName(o.site_id)} · {date(o.recorded_at)}, {time(o.recorded_at)} IST{o.site_id === 'site_upload' ? null : o.location_blur_m === undefined ? ` · ${metres(o.elevation_m)}` : ` · ${t('obs.blurred', { km: Math.round(o.location_blur_m / 1000) })}`} · <span className="text-ink-3">{o.id}</span></p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <PriorityPill score={o.priority?.score} />
            <button className="btn" onClick={() => void feedback('confirm')}><Check size={16} aria-hidden />{t('obs.confirm')}</button>
            <button className="btn" onClick={() => void feedback('noise')}><VolumeX size={16} aria-hidden />{t('obs.noise')}</button>
          </div>
        </div>
      </header>
      {toast && <p role="status" className="pop rise fixed right-5 top-20 z-40 px-5 py-3 font-medium">{toast}</p>}

      <div className="grid gap-4 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-8">
          <ErrorBoundary><Stage o={o} /></ErrorBoundary>
          {o.audio && (
            <ErrorBoundary>
              <div id="audio-panel"><Card title={t('obs.audio')} story="spectrogram"><AudioPanel a={o.audio} id={o.id} highlight={region} onHighlight={setRegion} /></Card></div>
            </ErrorBoundary>
          )}
          {o.image && (
            <ErrorBoundary>
              <div id="image-panel">
                <Card i={1} title={t('obs.image')} aside={o.image.heatmap_url && <button className={`btn ${heat ? 'btn-on' : ''}`} aria-pressed={heat} onClick={() => setHeat((v) => !v)}>{t('image.heat')}</button>}>
                  <div style={{ viewTransitionName: 'hero-media' }}><ImageWithBoxes image={o.image} heatmap={heat} highlight={box} /></div>
                  <p className="mt-4 flex flex-wrap gap-x-5 gap-y-1 text-sm text-ink-2">
                    {([['image.sharp', sim(o.image.quality_detail.blur)], ['image.brightness', sim(o.image.quality_detail.brightness)], ['image.occlusion', sim(o.image.quality_detail.occlusion)]] as const).map(([k, v]) => <span key={k}>{t(k)} <span className="text-ink-1">{v}</span></span>)}
                    <span className="text-ink-1">{t(o.image.quality_detail.ir ? 'image.night' : 'image.day')}</span>
                  </p>
                </Card>
              </div>
            </ErrorBoundary>
          )}
          {o.references.length > 0 && <References o={o} />}
          {single && <div className="grid items-start gap-4 md:grid-cols-2">{place}</div>}
          {(['audio', 'image'] as const).filter((k) => !o[k]).map((k) => <MissingModality key={k} modality={k} />)}
        </div>

        <aside className="space-y-4 lg:col-span-4">
          <Card i={1} story="decision-card"><Decision o={o} threshold={1 - m.thresholds.tau_novel} /></Card>
          <Card i={2} title={t('obs.tagExplain')} story="explanation" aside={<button className="btn btn-quiet btn-sm -mr-2 -mt-1" onClick={() => setLang(lang === 'en' ? 'ta' : 'en')}>{lang === 'en' ? 'தமிழ்' : 'EN'}</button>}>
            <p className="text-base leading-relaxed" lang={lang}>{(lang === 'ta' && o.explanation.ta) || o.explanation.en}</p>
            {o.explanation.evidence.length > 0 && <p className="mt-4 flex flex-wrap gap-1.5">{o.explanation.evidence.map((e) => <button key={e.kind + e.ref} className="btn btn-sm" onClick={() => show(e.kind, e.ref)}><ArrowUpLeft size={14} aria-hidden />{e.label}</button>)}</p>}
            <p className="mt-4 text-[13px] text-ink-3">{t(`obs.by.${o.explanation.source}`)}</p>
          </Card>
          {(o.audio || o.image) && <Sources o={o} conflictFrom={m.thresholds.tau_conflict} />}
          {(o.audio || o.image) && <ErrorBoundary><WhatIf o={o} m={m} key={params.get('whatif') ?? ''} /></ErrorBoundary>}
          {!single && place}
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
    <div className="space-y-4">
      <div className="flex items-center gap-5">
        <Seal fusion={f} id={o.id} threshold={threshold} />
        <div className="min-w-0 space-y-1.5">
          <h2 className="type-title">{f.bucket === 'known' && top ? top.species.common : t(`headline.${f.bucket}`)}</h2>
          {f.bucket === 'known' && top && <p><Confidence p={top.p} set={f.prediction_set} names={Object.fromEntries(f.top.map((s) => [s.species.key, s.species.common]))} /></p>}
          <p className="text-ink-2">{t(`reason.${f.reason}`)}</p>
        </div>
      </div>
      {f.closest_known && <ClosestKnown species={f.closest_known.species} similarity={f.closest_known.similarity} threshold={threshold} />}
      {f.bucket === 'ambiguous' && f.top.length > 1 && <p className="rounded-control bg-plane/55 p-4 font-medium">{t('obs.candidates', { a: f.top[0]!.species.common, b: f.top[1]!.species.common })}{f.co_occurrence_hint && <span className="mt-1 block font-normal text-ink-2">{t('obs.cooccur')}</span>}</p>}
      {f.would_resolve && <p className="text-ink-2">{t('obs.resolve')} {f.would_resolve.map((r) => t(`resolve.${r}`)).join(', ')}.</p>}
      {o.cluster_id && <Link className="btn group" to={`/discover/${o.cluster_id}`} viewTransition>{t('obs.cluster')}<ArrowRight size={15} aria-hidden className="transition-transform duration-200 group-hover:translate-x-0.5" /></Link>}
    </div>
  );
}

/** What the sound says, what the photo says, and whether they agree. Outside Known a species is only ever a candidate or "not a match". */
function Sources({ o, conflictFrom }: { o: Obs; conflictFrom: number }) {
  const { t } = useTranslation();
  const bucket: Bucket = o.fusion.bucket, how = bucket === 'known' ? 'obs.modTop' : bucket === 'unfamiliar' ? 'obs.modNear' : 'obs.modCandidates';
  const list = ([['audio', o.audio, AudioLines], ['image', o.image, Camera]] as const).filter((x): x is typeof x & { 1: ModalityOpinion } => !!x[1]);
  return (
    <Card i={3} title={t('obs.sources')} sub={t(how)}>
      <div className="space-y-6">
        {list.map(([name, mod, Icon]) => (
          <div key={name}>
            <p className="mb-2.5 flex items-center gap-2 text-ink-2"><Icon size={16} aria-hidden />{t(`modality.${name}`)}</p>
            <ul className="space-y-2.5">
              {mod.top.map((s, k) => (
                <li key={s.species.key}>
                  <p className="flex justify-between gap-3"><span className="truncate">{s.species.common}</span><span className="shrink-0 text-sm"><Confidence p={s.p} /></span></p>
                  <span className="mt-1.5 block h-1.5 rounded-full bg-surface-3"><span className={`grow-x block h-full rounded-full ${bucket === 'known' && !k ? 'bg-brand-700' : 'bg-ink-3'}`} style={{ width: pct(s.p), ['--i' as string]: k }} /></span>
                </li>
              ))}
              {!mod.top.length && <li>{t('headline.noise')}</li>}
            </ul>
          </div>
        ))}
        {o.audio && o.image && <div className="border-t border-hairline pt-5"><ConflictMeter value={o.fusion.conflict} threshold={conflictFrom} /></div>}
      </div>
    </Card>
  );
}

function Placement({ tax }: { tax: TaxonomyPlacement }) {
  const { t } = useTranslation();
  return (
    <Card i={6} title={t('obs.tagTaxonomy')} sub={tax.name ? t('obs.looksLike', { name: tax.common ? `${tax.common} (${tax.name})` : tax.name, rank: t(`obs.rank.${tax.rank}`) }) : `${tax.family}${tax.genus ? `, ${tax.genus}?` : ''}`}>
      <div className="space-y-2">
        {tax.name_p !== undefined && tax.rank !== 'genus' && tax.rank !== 'family' && <WeightBar label={t(`obs.rank.${tax.rank}`)} value={tax.name_p} />}
        {tax.family_p !== undefined && <WeightBar label={t('obs.family')} value={tax.family_p} />}
        {tax.genus_p !== undefined && <WeightBar label={t('obs.genus')} value={tax.genus_p} />}
      </div>
      {tax.traits && Object.keys(tax.traits).length > 0 && <p className="mt-4 flex flex-wrap gap-1.5">{Object.entries(tax.traits).map(([k, v]) => <span key={k} className="chip">{k}: {v.value} <span className="text-ink-2">{pct(v.p)}</span></span>)}</p>}
    </Card>
  );
}

const HIGHEST = 2700; // a little above Doddabetta, the highest point of the Nilgiris (2,637 m)
function Ecology({ o }: { o: Obs }) {
  const { t } = useTranslation();
  const e = o.ecology;
  const [lo, hi] = e.species_elev_range_m ?? [0, 0];
  const x = (m: number) => `${Math.min(100, Math.max(0, (m / HIGHEST) * 100))}%`;
  if (o.site_id === 'site_upload') return <Card i={5} title={t('obs.noPlace')} sub={t('obs.noPlaceHint')} />;
  const iucn: Species['iucn'] = o.fusion.top[0]?.species.iucn ?? o.fusion.closest_known?.species.iucn;
  return (
    <Card i={5} title={t('obs.tagEcology')} aside={iucn && <span className="chip" title={t('eco.iucn')}>IUCN {t(`iucn.${iucn}`)}</span>}>
      <p className="flex items-baseline gap-2.5"><b className="type-figure">{pct(e.plausibility)}</b><span className="text-ink-2">{t('obs.plausible')}</span></p>
      {e.species_elev_range_m && (
        <div className="mt-5">
          <div className="relative h-7">
            <div className="absolute inset-x-0 top-3 h-1.5 rounded-full bg-surface-3" />
            <div className="grow-x absolute top-3 h-1.5 rounded-full bg-brand-700" style={{ left: x(lo), width: `calc(${x(hi)} - ${x(lo)})` }} />
            <div className="absolute top-1 h-6 w-1 -translate-x-1/2 rounded-full bg-ink-1 ring-3 ring-surface-1" style={{ left: x(e.elevation_m) }} />
          </div>
          <p className="mt-1.5 text-sm text-ink-2">{t('obs.elev', { here: metres(e.elevation_m), lo: metres(lo), hi: metres(hi) })}</p>
        </div>
      )}
      <p className="mt-3 text-sm text-ink-2">{t('obs.records', { n: e.nearby_records })}{e.month_prior !== undefined && ` · ${t('obs.month', { p: pct(e.month_prior) })}`}</p>
      {e.flags.map((fl) => <p key={fl} className="mt-3 flex items-center gap-2 rounded-control bg-status-warning/12 px-3 py-2"><Flag size={15} className="shrink-0 text-status-warning" aria-hidden />{t(`flag.${fl}`)}</p>)}
      <p className="mt-4 text-[13px] text-ink-3">{t('obs.flagOnly')}</p>
    </Card>
  );
}

function References({ o }: { o: Obs }) {
  const { t } = useTranslation();
  const toggle = usePlayer((s) => s.toggle), on = usePlayer((s) => (s.playing ? s.url : null));
  return (
    <Card i={2} title={t('obs.refs')} sub={t('obs.refsSub')}>
      <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {o.references.map((r, i) => (
          <li key={r.species.key + i} className="flex items-center gap-4 rounded-control bg-plane/55 p-3">
            {r.thumb_url || r.kind === 'image'
              ? <img src={r.thumb_url ?? r.url} alt="" loading="lazy" className="h-14 w-20 shrink-0 rounded-lg bg-media object-cover" />
              : <button className={`btn btn-icon !size-14 shrink-0 !rounded-lg ${on === r.url ? 'btn-primary' : ''}`} aria-label={`${t(on === r.url ? 'player.pause' : 'player.play')} ${r.species.common}`} onClick={() => void toggle(r.url, r.species.common)}>{on === r.url ? <Pause size={18} /> : <Play size={18} />}</button>}
            <span className="min-w-0"><span className="block truncate font-medium">{r.species.common}</span><span className="block text-sm text-ink-2">{t('obs.similar', { s: sim(r.similarity) })}</span></span>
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
      <AnimalStage subject={subject} urls={urls} className="h-[430px]">
        <div className="absolute left-6 top-6"><StageCaption bucket={f.bucket} species={species} tax={o.taxonomy_placement} subject={subject} titled={false} /></div>
        <div className="absolute bottom-6 left-6 flex items-center gap-4">
          {a ? (
            <button className="btn btn-primary btn-lg" onClick={() => void p.toggle(p.url && urls.includes(p.url) ? p.url : a.clip_url, o.id)}>
              {mine && p.playing ? <Pause size={17} aria-hidden /> : <Play size={17} aria-hidden />}{mine && p.playing ? t('stage.pause') : t('stage.listen')}
            </button>
          ) : <span className="text-ink-2">{t('stage.noAudio')}</span>}
          {mine && p.playing && <span className="flex items-center gap-2 text-brand-300"><span className="size-2 animate-pulse rounded-full bg-brand-700" />{t('stage.now')}</span>}
        </div>
      </AnimalStage>
    </section>
  );
}
