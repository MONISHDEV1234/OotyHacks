import type { EChartsType } from 'echarts/core';
import { ArrowLeft, ArrowRight, Lasso, Play, Square, X } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams } from 'react-router';
import { BucketBadge, PriorityPill, ScoreBreakdown } from '@/components/evidence/badges';
import { axis, Chart } from '@/components/ui/Chart';
import { Card, PageTitle } from '@/components/ui/layout';
import { RangeSlider } from '@/components/ui/Slider';
import { EmptyState, Query, Skeleton } from '@/components/ui/states';
import { BUCKET, BUCKETS, INK } from '@/lib/buckets';
import { clipUrl, count, date, siteName, time } from '@/lib/format';
import { useApi } from '@/lib/hooks';
import { audio, usePlayer } from '@/lib/player';
import type { Cluster, MapPoints, Observation, ObservationSummary } from '@/lib/types';

export default function Discover() {
  const { t } = useTranslation();
  const map = useApi<MapPoints>('/map');
  const clusters = useApi<Cluster[]>('/clusters');
  return (
    <div>
      <PageTitle title={t('nav.discover')} sub={t('discover.sub')} />
      <Query q={map} fallback={<Skeleton className="h-[70vh]" />}>{(m) => <Query q={clusters}>{(c) => <Space m={m} clusters={c} />}</Query>}</Query>
    </div>
  );
}

const inPolygon = (x: number, y: number, poly: number[][]) => poly.reduce((inside, [xi = 0, yi = 0], i) => {
  const [xj = 0, yj = 0] = poly[(i + poly.length - 1) % poly.length]!;
  return (yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi ? !inside : inside;
}, false);

function Space({ m, clusters }: { m: MapPoints; clusters: Cluster[] }) {
  const { t } = useTranslation();
  const nav = useNavigate();
  const { cid } = useParams();
  const [mode, setMode] = useState<'bucket' | 'cluster'>('bucket');
  const [hours, setHours] = useState<[number, number]>([0, 23]);
  const [lasso, setLasso] = useState(false);
  const [picked, setPicked] = useState<number[]>([]);
  const [ready, setReady] = useState(false);
  const [point, setPoint] = useState<number | null>(null);
  const chart = useRef<EChartsType | null>(null);
  const focus = mode === 'cluster' || cid ? cid ?? clusters[0]?.id : undefined;

  const title = useCallback((c: Cluster) => (c.artefact_p >= 0.5 ? t('discover.artefact') : c.taxonomy_placement?.family ?? c.id), [t]);
  // names of neighbours go above and below in turn, so they never sit on each other
  const below = useMemo(() => {
    const wide = (Math.max(...m.x) - Math.min(...m.x)) * 0.14, high = (Math.max(...m.y) - Math.min(...m.y)) * 0.06, out = new Set<string>();
    for (const c of [...clusters].sort((a, b) => b.centroid[1] - a.centroid[1])) {
      if (clusters.some((o) => o.id !== c.id && o.artefact_p < 0.5 && !out.has(o.id) && o.centroid[1] >= c.centroid[1] && Math.abs(o.centroid[0] - c.centroid[0]) < wide && o.centroid[1] - c.centroid[1] < high)) out.add(c.id);
    }
    return out;
  }, [m, clusters]);

  const narrow = window.innerWidth < 640; // on a phone the names of known species need room at the sides
  const option = useMemo(() => {
    const lit = clusters.find((c) => c.id === focus), middle = (Math.max(...m.x) + Math.min(...m.x)) / 2;
    const idx = m.id.map((_, i) => i).filter((i) => m.hour[i]! >= hours[0] && m.hour[i]! <= hours[1]);
    const series = (name: string, color: string, rows: number[], size: number, opacity: number) => ({
      name, type: 'scatter', data: rows.map((i) => [m.x[i]!, m.y[i]!, i]), symbolSize: size, large: true, largeThreshold: 500,
      progressive: 1500, itemStyle: { color, opacity },
    });
    const points = focus
      ? [series(t('discover.other'), INK.axis, idx.filter((i) => m.cluster[i] !== focus), 2.5, 0.55), series(lit ? title(lit) : focus, BUCKET.unfamiliar.light, idx.filter((i) => m.cluster[i] === focus), 5, 0.95)]
      : ([...BUCKETS].reverse()).map((b) => series(t(BUCKET[b].labelKey), BUCKET[b].light, idx.filter((i) => m.bucket[i] === b), b === 'noise' ? 2 : 3.2, b === 'noise' ? 0.5 : 0.8));
    return {
      grid: narrow ? { left: 74, right: 84, top: 92, bottom: 20 } : { left: 24, right: 24, top: 56, bottom: 24 }, legend: { top: 18, left: 20, right: 64, textStyle: { color: INK.ink2, fontSize: 13 }, itemWidth: 9, itemHeight: 9, itemGap: 18, icon: 'circle', data: points.map((s) => s.name).reverse() },
      xAxis: axis({ type: 'value', show: false, scale: true }), yAxis: axis({ type: 'value', show: false, scale: true }),
      dataZoom: [{ type: 'inside', xAxisIndex: 0, filterMode: 'none' }, { type: 'inside', yAxisIndex: 0, filterMode: 'none' }],
      toolbox: { show: false },
      brush: { xAxisIndex: 0, yAxisIndex: 0, throttleType: 'debounce', brushStyle: { color: `${INK.brand700}1f`, borderColor: INK.brand700 } },
      tooltip: {
        confine: true,
        formatter: (p: { value: number[]; seriesType: string; name: string }) => {
          const i = p.value[2];
          return i === undefined ? p.name : `${m.id[i]!.startsWith('obs') ? m.id[i] : t('discover.point')}<br/>${t(BUCKET[m.bucket[i]!].labelKey)} · ${m.site[i]} · ${m.hour[i]}:00`;
        },
      },
      series: [
        ...points,
        { name: 'anchors', type: 'scatter', symbolSize: 6, z: 5, itemStyle: { color: INK.ink2 }, labelLayout: { hideOverlap: true },
          label: { show: true, formatter: '{b}', position: 'right', color: INK.ink2, fontSize: narrow ? 11 : 12, textBorderColor: INK.plane, textBorderWidth: 3 },
          data: m.anchors.slice(0, 15).map((a) => ({ name: a.species.common, value: [a.x, a.y], label: { position: a.x < middle ? 'left' : 'right' } })) },
        { name: 'clusters', type: 'effectScatter', z: 6, emphasis: { scale: 2.2, label: { fontSize: 15 } }, rippleEffect: { scale: 3, brushType: 'stroke' }, labelLayout: { hideOverlap: true, moveOverlap: 'shiftY' },
          label: { show: true, formatter: '{b}', position: 'top', fontSize: 13, fontWeight: 600, color: INK.ink1, textBorderColor: INK.plane, textBorderWidth: 4 },
          data: clusters.map((c) => ({ id: c.id, name: title(c), value: [...c.centroid], label: { position: c.artefact_p >= 0.5 ? 'left' : below.has(c.id) ? 'bottom' : 'top' }, symbolSize: c.id === focus ? 15 : 9,
            itemStyle: { color: c.artefact_p >= 0.5 ? BUCKET.noise.light : BUCKET.unfamiliar.light } })) },
      ],
    };
  }, [m, clusters, focus, hours, t, title, below, narrow]);

  const onReady = useCallback((c: EChartsType) => {
    chart.current = c;
    setReady(true);
    c.on('click', (p) => {
      if (p.seriesName === 'clusters') void nav(`/discover/${(p.data as { id: string }).id}`);
      else { const i = (p.value as number[])?.[2]; if (i !== undefined) setPoint(i); }
    });
    c.on('brushEnd', (e) => {
      const poly = (e as { areas: { coordRange?: number[][] }[] }).areas[0]?.coordRange;
      setPicked(poly ? m.id.map((_, i) => i).filter((i) => inPolygon(m.x[i]!, m.y[i]!, poly)) : []);
    });
  }, [m, nav]);

  useEffect(() => {
    const c = chart.current;
    if (!c) return;
    c.dispatchAction({ type: 'takeGlobalCursor', key: 'brush', brushOption: { brushType: lasso ? 'polygon' : false } });
    if (!lasso) { c.dispatchAction({ type: 'brush', areas: [] }); setPicked([]); }
  }, [lasso, option, ready]);

  const cluster = clusters.find((c) => c.id === cid);
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(22rem,1fr)]">
      <div className="xl:sticky xl:top-20">
        <section className="card overflow-hidden" aria-label={t('discover.aria')}>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-3 border-b border-hairline p-3 pl-5">
            <span className="flex items-center gap-3">
              <span className="text-ink-2">{t('discover.hours')} <b className="inline-block w-[4.6em] font-medium text-ink-1 tabular-nums">{hours[0]}–{hours[1]}</b></span>
              <RangeSlider value={hours} min={0} max={23} onChange={setHours} labels={[t('discover.from'), t('discover.to')]} />
            </span>
            <span className="ml-auto flex flex-wrap items-center gap-2">
              <button className={`btn ${lasso ? 'btn-on' : ''}`} onClick={() => setLasso((v) => !v)} aria-pressed={lasso} title={t('discover.lassoHint')}><Lasso size={16} aria-hidden />{t('discover.lasso')}</button>
              <span className="seg" role="group" aria-label={t('discover.show')}>
                <button aria-pressed={!focus} onClick={() => { setMode('bucket'); if (cid) void nav('/discover'); }}>{t('discover.byBucket')}</button>
                <button aria-pressed={!!focus} onClick={() => setMode('cluster')}>{t('discover.byCluster')}</button>
              </span>
            </span>
          </div>
          <div className="relative bg-plane/60">
            <Chart height={Math.max(460, window.innerHeight - 250)} label={t('discover.aria')} option={option} onReady={onReady} toggle="right-3 top-3"
              table={{ head: ['cluster', 'size', 'sites', 'nights', 'purity', 'artefact'], rows: clusters.map((c) => [c.id, c.size, c.sites.length, c.nights, c.bio_purity, c.artefact_p]) }} />
          </div>
        </section>
        {picked.length > 0 && <Selection m={m} picked={picked} />}
      </div>
      <div className="space-y-4">
        {point !== null && <PointCard id={m.id[point]!} onClose={() => setPoint(null)} />}
        {cluster ? <Detail key={cluster.id} c={cluster} />
          : clusters.length === 0 ? <EmptyState title={t('discover.none')} />
            : <>
              <h2 className="px-1 text-[1.0625rem] font-semibold tracking-[-0.012em]">{t('discover.groups', { n: clusters.length })}</h2>
              {clusters.map((c, i) => <ClusterCard key={c.id} c={c} i={i} onPoint={(on) => chart.current?.dispatchAction({ type: on ? 'highlight' : 'downplay', seriesName: 'clusters', dataIndex: i })} />)}
            </>}
      </div>
    </div>
  );
}

function Selection({ m, picked }: { m: MapPoints; picked: number[] }) {
  const { t } = useTranslation();
  const sites = new Set(picked.map((i) => m.site[i]));
  return (
    <div className="card rise mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 px-5 py-3.5" aria-live="polite">
      <b className="text-lg font-semibold tracking-[-0.02em]">{t('discover.selected', { n: count(picked.length) })}</b>
      {BUCKETS.map((b) => <span key={b} className="flex items-center gap-2 text-ink-2"><span className="size-2.5 rounded-full" style={{ background: BUCKET[b].light }} aria-hidden />{t(BUCKET[b].labelKey)}<span className="text-ink-1 tabular-nums">{picked.filter((i) => m.bucket[i] === b).length}</span></span>)}
      <span className="text-ink-2">{t('discover.selSites', { n: sites.size })}</span>
    </div>
  );
}

function PointCard({ id, onClose }: { id: string; onClose: () => void }) {
  const { t } = useTranslation();
  const q = useApi<Observation>(`/observations/${id}`, id.startsWith('obs'));
  return (
    <Card tag={t('discover.pointTag')} aside={<button className="btn btn-quiet btn-sm btn-icon -mr-2 -mt-1" onClick={onClose} aria-label={t('player.close')}><X size={16} /></button>}>
      {!id.startsWith('obs') ? <p className="text-ink-2">{t('discover.unlinked')}</p> : !q.data ? <Skeleton /> : (
        <div className="space-y-3">
          <img src={q.data.image?.thumb_url ?? q.data.audio?.spectrogram_url} alt="" className="h-32 w-full rounded-control bg-media object-cover" />
          <div className="flex flex-wrap items-center justify-between gap-2"><BucketBadge bucket={q.data.fusion.bucket} /><span className="text-[13px] text-ink-2">{siteName(q.data.site_id)} · {date(q.data.recorded_at)}, {time(q.data.recorded_at)}</span></div>
          <Link className="btn" to={`/obs/${id}`} viewTransition>{t('discover.open')}<ArrowRight size={15} aria-hidden /></Link>
        </div>
      )}
    </Card>
  );
}

function Spark({ values }: { values: number[] }) {
  const max = Math.max(...values, 1);
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * 100},${24 - (v / max) * 22}`).join(' ');
  return (
    <svg viewBox="0 0 100 26" preserveAspectRatio="none" className="h-7 w-24" aria-label={values.join(', ')}>
      <polyline points={pts} fill="none" stroke="var(--color-brand-700)" strokeWidth="2" vectorEffect="non-scaling-stroke" pathLength={1} className="draw-line" />
    </svg>
  );
}

const kindOf = (c: Cluster) => (c.exemplars.every((e) => e.modalities.audio?.present) ? 'sounds' : c.exemplars.every((e) => e.modalities.image?.present) ? 'photos' : 'signals');
const placed = (c: Cluster) => c.taxonomy_placement && `${c.taxonomy_placement.family}${c.taxonomy_placement.genus ? ` · ${c.taxonomy_placement.genus}?` : ''}`;

/** One group of unfamiliar signals, shown by its own photos or sounds. Pointing at the card lights the group up on the map. */
function ClusterCard({ c, i, onPoint }: { c: Cluster; i: number; onPoint: (on: boolean) => void }) {
  const { t } = useTranslation();
  const artefact = c.artefact_p >= 0.5, name = placed(c);
  return (
    <Link to={`/discover/${c.id}`} data-story="cluster-card" onMouseEnter={() => onPoint(true)} onMouseLeave={() => onPoint(false)} onFocus={() => onPoint(true)} onBlur={() => onPoint(false)}
      className="card card-live press rise group block p-4" style={{ ['--i' as string]: Math.min(i, 8) }}>
      <div className="grid grid-cols-4 gap-1.5" aria-hidden>
        {c.exemplars.slice(0, 4).map((e) => <span key={e.id} className="block h-16 overflow-hidden rounded-[10px] bg-media"><img src={e.thumb_url ?? e.mini_spec_url} alt="" loading="lazy" className={`size-full object-cover ${artefact ? 'opacity-45 grayscale' : ''}`} /></span>)}
      </div>
      <div className="mt-3.5 flex items-start justify-between gap-4 px-1">
        <div className="min-w-0">
          <p className="truncate text-[1.0625rem] font-semibold tracking-[-0.012em]">{artefact ? t('discover.maybeArtefact') : name ?? t('discover.noFamily')}</p>
          <p className="mt-0.5 text-[13px] text-ink-2">{t(`discover.title.${kindOf(c)}`, { n: c.size, sites: c.sites.length })} · {t('discover.chipNights', { n: c.nights })}</p>
        </div>
        <span className="shrink-0 text-right" title={t('priority.title')}><b className="block text-xl font-semibold leading-6 tracking-[-0.03em]">{Math.round(c.priority.score)}</b><span className="text-xs text-ink-3">{t('feed.byPriority').toLowerCase()}</span></span>
      </div>
    </Link>
  );
}

function Detail({ c }: { c: Cluster }) {
  const { t } = useTranslation();
  const q = useApi<Cluster & { members: ObservationSummary[] }>(`/clusters/${c.id}`);
  const clips = c.exemplars.filter((e) => e.mini_spec_url).map((e) => ({ id: e.id, url: clipUrl(e.mini_spec_url!) }));
  const [at, setAt] = useState<number | null>(null);
  const play = usePlayer((s) => s.play);

  // play exemplars one after another
  useEffect(() => {
    if (at === null) return;
    const clip = clips[at];
    if (!clip) { setAt(null); return; }
    const next = () => setAt((a) => (a === null ? null : a + 1));
    audio.addEventListener('ended', next);
    void play(clip.url, clip.id);
    return () => audio.removeEventListener('ended', next);
  }, [at]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => usePlayer.getState().stop(), []);

  const hours = useMemo(() => ({
    grid: { left: 28, right: 4, top: 6, bottom: 20 }, tooltip: {},
    xAxis: axis({ type: 'category', data: Array.from({ length: 24 }, (_, h) => h) }), yAxis: axis({ type: 'value', minInterval: 1 }),
    series: [{ type: 'bar', data: c.hour_histogram, itemStyle: { color: INK.brand700, borderRadius: [4, 4, 0, 0] } }],
  }), [c]);

  const name = placed(c), artefact = c.artefact_p >= 0.5;
  return (
    <div className="space-y-4">
      <Link to="/discover" className="btn btn-quiet btn-sm -ml-2"><ArrowLeft size={15} aria-hidden />{t('discover.allGroups')}</Link>
      <Card title={artefact ? t('discover.maybeArtefact') : name ?? t('discover.noFamily')} story="cluster-card" sub={t(`discover.title.${kindOf(c)}`, { n: c.size, sites: c.sites.length })} aside={<PriorityPill score={c.priority.score} />}>
        <p>{c.taxonomy_placement ? t(c.taxonomy_placement.genus ? 'discover.placement' : 'discover.placementFamily', { family: c.taxonomy_placement.family, genus: c.taxonomy_placement.genus }) : t(artefact ? 'headline.noise' : 'discover.noPlacement')}</p>
        <div className="mt-4 flex items-end justify-between gap-4 rounded-control bg-plane/60 px-4 py-3">
          <span><span className="tag block">{t('discover.recurrence')}</span><span className="font-medium">{t('discover.chipNights', { n: c.nights })}</span></span><Spark values={c.recurrence} />
        </div>
        <dl className="mt-4 grid grid-cols-2 gap-4 text-ink-2">
          <div><dt className="tag">{t('discover.purity')}</dt><dd className="mt-0.5 text-lg font-semibold text-ink-1">{c.bio_purity.toFixed(2)}</dd></div>
          <div><dt className="tag">{t('discover.artefactP')}</dt><dd className="mt-0.5 text-lg font-semibold text-ink-1">{c.artefact_p.toFixed(2)}</dd></div>
        </dl>
        <p className="tag mb-3 mt-5">{t('inbox.why')}</p>
        <ScoreBreakdown priority={c.priority} labels />
        <div className="mt-6 flex flex-wrap gap-2">
          {clips.length > 0 && (
            <button className="btn btn-primary" onClick={() => { if (at === null) setAt(0); else { setAt(null); audio.pause(); } }}>
              {at === null ? <Play size={15} aria-hidden /> : <Square size={15} aria-hidden />}{at === null ? t('discover.listen') : `${at + 1} / ${clips.length}`}
            </button>
          )}
          <Link className="btn group" to="/inbox" viewTransition>{t('nav.inbox')}<ArrowRight size={15} aria-hidden className="transition-transform duration-200 group-hover:translate-x-0.5" /></Link>
        </div>
      </Card>
      <Card i={1} title={t('discover.exemplars')}>
        <div className="grid grid-cols-3 gap-2">
          {c.exemplars.map((e) => (
            <Link key={e.id} to={`/obs/${e.id}`} viewTransition title={`${siteName(e.site_id)} · ${date(e.recorded_at)}`} className={`press block overflow-hidden rounded-[10px] bg-media ring-offset-2 ring-offset-surface-1 ${at !== null && clips[at]?.id === e.id ? 'ring-2 ring-brand-700' : 'hover:ring-1 hover:ring-axis'}`}>
              <img src={e.thumb_url ?? e.mini_spec_url} alt={e.id} loading="lazy" className="h-20 w-full object-cover" />
            </Link>
          ))}
        </div>
      </Card>
      <Card i={2} title={t('discover.hourTag')}><Chart height={150} label={t('discover.hourTag')} option={hours} /></Card>
      <Card i={3} title={t('discover.members')}>
        <ul className="-mx-2 max-h-72 overflow-auto">
          {q.data?.members.map((x) => <li key={x.id}><Link to={`/obs/${x.id}`} viewTransition className="flex justify-between gap-3 rounded-lg px-2 py-1.5 hover:bg-surface-3"><span>{siteName(x.site_id)}</span><span className="text-ink-2">{date(x.recorded_at)}, {time(x.recorded_at)}</span></Link></li>)}
        </ul>
      </Card>
    </div>
  );
}
