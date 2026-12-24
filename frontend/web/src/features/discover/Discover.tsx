import type { EChartsType } from 'echarts/core';
import { Lasso, Play, Square, X } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams } from 'react-router';
import { BucketBadge, PriorityPill, ScoreBreakdown } from '@/components/evidence/badges';
import { axis, Chart } from '@/components/ui/Chart';
import { Card, PageTitle } from '@/components/ui/layout';
import { Query, Skeleton } from '@/components/ui/states';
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
      <PageTitle tag={t('discover.tag')} title={t('nav.discover')} sub={t('discover.sub')} />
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

  const option = useMemo(() => {
    const idx = m.id.map((_, i) => i).filter((i) => m.hour[i]! >= hours[0] && m.hour[i]! <= hours[1]);
    const series = (name: string, color: string, rows: number[], size: number, opacity: number) => ({
      name, type: 'scatter', data: rows.map((i) => [m.x[i]!, m.y[i]!, i]), symbolSize: size, large: true, largeThreshold: 500,
      progressive: 1500, itemStyle: { color, opacity },
    });
    const points = focus
      ? [series(t('discover.other'), INK.axis, idx.filter((i) => m.cluster[i] !== focus), 2.5, 0.55), series(focus, BUCKET.unfamiliar.light, idx.filter((i) => m.cluster[i] === focus), 5, 0.95)]
      : ([...BUCKETS].reverse()).map((b) => series(t(BUCKET[b].labelKey), BUCKET[b].light, idx.filter((i) => m.bucket[i] === b), b === 'noise' ? 2 : 3.2, b === 'noise' ? 0.5 : 0.8));
    return {
      grid: { left: 8, right: 8, top: 34, bottom: 8 }, legend: { top: 4, textStyle: { color: INK.ink2 }, itemWidth: 10, data: points.map((s) => s.name) },
      xAxis: axis({ type: 'value', show: false, scale: true }), yAxis: axis({ type: 'value', show: false, scale: true }),
      dataZoom: [{ type: 'inside', xAxisIndex: 0, filterMode: 'none' }, { type: 'inside', yAxisIndex: 0, filterMode: 'none' }],
      toolbox: { show: false },
      brush: { xAxisIndex: 0, yAxisIndex: 0, throttleType: 'debounce', brushStyle: { color: 'rgb(90 169 255 / .08)', borderColor: INK.ink1 } },
      tooltip: {
        confine: true,
        formatter: (p: { value: number[]; seriesType: string; name: string }) => {
          const i = p.value[2];
          return i === undefined ? p.name : `${m.id[i]!.startsWith('obs') ? m.id[i] : t('discover.point')}<br/>${t(BUCKET[m.bucket[i]!].labelKey)} · ${m.site[i]} · ${m.hour[i]}:00`;
        },
      },
      series: [
        ...points,
        { name: 'anchors', type: 'scatter', symbolSize: 7, z: 5, itemStyle: { color: INK.ink1 }, labelLayout: { hideOverlap: true },
          label: { show: true, formatter: '{b}', position: 'right', color: INK.ink1, fontSize: 11, textBorderColor: INK.surface, textBorderWidth: 3 },
          data: m.anchors.slice(0, 15).map((a) => ({ name: a.species.common, value: [a.x, a.y] })) },
        { name: 'clusters', type: 'effectScatter', z: 6, emphasis: { scale: 2.2, label: { fontSize: 13, fontWeight: 600 } }, rippleEffect: { scale: 3, brushType: 'stroke' }, labelLayout: { hideOverlap: true },
          label: { show: true, formatter: '{b}', position: 'top', fontFamily: 'IBM Plex Mono', fontSize: 10, color: INK.ink1, textBorderColor: INK.surface, textBorderWidth: 3 },
          data: clusters.map((c) => ({ name: c.artefact_p >= 0.5 ? `${c.id} · ${t('discover.artefact')}` : c.id, value: [...c.centroid], symbolSize: c.id === focus ? 13 : 8,
            itemStyle: { color: c.artefact_p >= 0.5 ? BUCKET.noise.light : BUCKET.unfamiliar.light } })) },
      ],
    };
  }, [m, clusters, focus, hours, t]);

  const onReady = useCallback((c: EChartsType) => {
    chart.current = c;
    setReady(true);
    c.on('click', (p) => {
      if (p.seriesName === 'clusters') void nav(`/discover/${String(p.name).split(' ')[0]}`);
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
    <div className="grid gap-4 xl:grid-cols-3">
      <div className="xl:col-span-2">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <span className="seg" role="group">
            <button aria-pressed={!focus} onClick={() => { setMode('bucket'); if (cid) void nav('/discover'); }}>{t('discover.byBucket')}</button>
            <button aria-pressed={!!focus} onClick={() => setMode('cluster')}>{t('discover.byCluster')}</button>
          </span>
          <button className={`btn ${lasso ? 'btn-on' : ''}`} onClick={() => setLasso((v) => !v)} aria-pressed={lasso}><Lasso size={14} />{t('discover.lasso')}</button>
          <label className="field flex items-center gap-2 font-mono text-xs">{t('discover.hours')} {hours[0]}–{hours[1]}
            <input type="range" min={0} max={23} value={hours[0]} onChange={(e) => setHours([Math.min(Number(e.target.value), hours[1]), hours[1]])} aria-label={t('discover.from')} className="w-20 accent-brand-700" />
            <input type="range" min={0} max={23} value={hours[1]} onChange={(e) => setHours([hours[0], Math.max(Number(e.target.value), hours[0])])} aria-label={t('discover.to')} className="w-20 accent-brand-700" />
          </label>
          <span className="tag ml-auto">{t('discover.points', { n: count(m.id.length) })}</span>
        </div>
        <div className="card grid-paper overflow-hidden">
          <Chart height={Math.max(480, window.innerHeight - 280)} label={t('discover.aria')} option={option} onReady={onReady}
            table={{ head: ['cluster', 'size', 'sites', 'nights', 'purity', 'artefact'], rows: clusters.map((c) => [c.id, c.size, c.sites.length, c.nights, c.bio_purity, c.artefact_p]) }} />
        </div>
        {picked.length > 0 && <Selection m={m} picked={picked} />}
      </div>
      <div className="space-y-3 xl:max-h-[calc(100vh-12rem)] xl:overflow-auto xl:pr-1">
        {point !== null && <PointCard id={m.id[point]!} onClose={() => setPoint(null)} />}
        {cluster ? <Detail key={cluster.id} c={cluster} /> : clusters.length === 0 ? <p>{t('discover.none')}</p> : clusters.map((c, i) => <ClusterCard key={c.id} c={c} i={i} onPoint={(on) => chart.current?.dispatchAction({ type: on ? 'highlight' : 'downplay', seriesName: 'clusters', dataIndex: i })} />)}
      </div>
    </div>
  );
}

function Selection({ m, picked }: { m: MapPoints; picked: number[] }) {
  const { t } = useTranslation();
  const sites = new Set(picked.map((i) => m.site[i]));
  return (
    <div className="card rise mt-2 flex flex-wrap items-center gap-3 p-3" aria-live="polite">
      <b className="font-mono">{t('discover.selected', { n: count(picked.length) })}</b>
      {BUCKETS.map((b) => <span key={b} className="flex items-center gap-1"><BucketBadge bucket={b} size="sm" /><span className="font-mono text-xs">{picked.filter((i) => m.bucket[i] === b).length}</span></span>)}
      <span className="text-ink-2">{t('discover.selSites', { n: sites.size })}</span>
    </div>
  );
}

function PointCard({ id, onClose }: { id: string; onClose: () => void }) {
  const { t } = useTranslation();
  const q = useApi<Observation>(`/observations/${id}`, id.startsWith('obs'));
  return (
    <Card tag={t('discover.pointTag')} aside={<button onClick={onClose} aria-label={t('player.close')}><X size={14} /></button>}>
      {!id.startsWith('obs') ? <p className="text-ink-2">{t('discover.unlinked')}</p> : !q.data ? <Skeleton /> : (
        <div className="space-y-2">
          <BucketBadge bucket={q.data.fusion.bucket} />
          <p className="font-mono text-xs">{q.data.id} · {siteName(q.data.site_id)} · {date(q.data.recorded_at)} {time(q.data.recorded_at)}</p>
          <img src={q.data.audio?.spectrogram_url ?? q.data.image?.thumb_url} alt="" className="h-20 w-full rounded-control object-cover" />
          <Link className="btn" to={`/obs/${id}`} viewTransition>{t('discover.open')} →</Link>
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
      <polyline points={pts} fill="none" stroke="var(--color-brand-700)" strokeWidth="2" vectorEffect="non-scaling-stroke" pathLength={1} strokeDasharray={1} strokeDashoffset={1} style={{ animation: 'draw 1.2s ease-out .2s forwards' }} />
    </svg>
  );
}

/** One group of unfamiliar signals, shown by its own photos or sounds. Pointing at the card lights the group up on the map. */
function ClusterCard({ c, i, onPoint }: { c: Cluster; i: number; onPoint: (on: boolean) => void }) {
  const { t } = useTranslation();
  const artefact = c.artefact_p >= 0.5;
  const kind = c.exemplars.every((e) => e.modalities.audio?.present) ? 'sounds' : c.exemplars.every((e) => e.modalities.image?.present) ? 'photos' : 'signals';
  const placed = c.taxonomy_placement && `${c.taxonomy_placement.family}${c.taxonomy_placement.genus ? ` · ${c.taxonomy_placement.genus}?` : ''}`;
  return (
    <Link to={`/discover/${c.id}`} data-story="cluster-card" onMouseEnter={() => onPoint(true)} onMouseLeave={() => onPoint(false)} onFocus={() => onPoint(true)} onBlur={() => onPoint(false)}
      className={`card card-live press rise block p-3.5 hover:bg-mist ${artefact ? 'bg-[repeating-linear-gradient(45deg,transparent,transparent_6px,var(--color-hairline)_6px,var(--color-hairline)_7px)]' : ''}`} style={{ ['--i' as string]: i }}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate font-semibold">{placed ?? t(`discover.title.${kind}`, { n: c.size, sites: c.sites.length })}</p>
          <p className="mt-0.5 text-xs text-ink-2"><span className="font-mono">{c.id}</span> · {placed ? t(`discover.title.${kind}`, { n: c.size, sites: c.sites.length }) : t(artefact ? 'headline.noise' : 'discover.noFamily')}</p>
        </div>
        {artefact && <span className="chip">{t('discover.artefact')}?</span>}
        <PriorityPill score={c.priority.score} />
      </div>
      <div className="mt-3 grid grid-cols-4 gap-1.5" aria-hidden>
        {c.exemplars.slice(0, 4).map((e) => <span key={e.id} className="block h-12 overflow-hidden rounded-md bg-media"><img src={e.thumb_url ?? e.mini_spec_url} alt="" loading="lazy" className="size-full object-cover" /></span>)}
      </div>
      <div className="mt-2.5 flex items-center justify-between gap-2"><span className="tag">{t('discover.chipNights', { n: c.nights })}</span><Spark values={c.recurrence} /></div>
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

  return (
    <div className="space-y-3">
      <Card tag={t('discover.clusterTag')} title={c.id} story="cluster-card" aside={<Link to="/discover" aria-label={t('player.close')}><X size={16} /></Link>}>
        <p>{c.taxonomy_placement ? t('discover.placement', { family: c.taxonomy_placement.family, genus: c.taxonomy_placement.genus ?? '—' }) : t(c.artefact_p >= 0.5 ? 'headline.noise' : 'discover.noPlacement')}</p>
        <p className="font-mono text-xs text-ink-2">{t('discover.stats', { size: c.size, sites: c.sites.length, nights: c.nights })} · {c.sites.join(', ')}</p>
        <div className="my-2 flex items-end justify-between"><span className="tag">{t('discover.recurrence')}</span><Spark values={c.recurrence} /></div>
        <p className="font-mono text-xs">{t('discover.purity')} {c.bio_purity.toFixed(2)} · {t('discover.artefactP')} {c.artefact_p.toFixed(2)}</p>
        <div className="mt-3"><ScoreBreakdown priority={c.priority} labels /></div>
        <div className="mt-3 flex gap-2">
          {clips.length > 0 && (
            <button className="btn btn-primary" onClick={() => { if (at === null) setAt(0); else { setAt(null); audio.pause(); } }}>
              {at === null ? <Play size={14} /> : <Square size={14} />}{at === null ? t('discover.listen') : `${at + 1} / ${clips.length}`}
            </button>
          )}
          <Link className="btn" to="/inbox" viewTransition>{t('nav.inbox')} →</Link>
        </div>
      </Card>
      <Card i={1} tag={t('discover.exemplars')}>
        <div className="grid grid-cols-3 gap-1.5">
          {c.exemplars.map((e) => (
            <Link key={e.id} to={`/obs/${e.id}`} viewTransition title={e.id} className={`block overflow-hidden rounded-control border-2 transition-transform ${at !== null && clips[at]?.id === e.id ? 'scale-105 border-brand-900' : 'border-transparent'}`}>
              <img src={e.mini_spec_url ?? e.thumb_url} alt={e.id} loading="lazy" className="h-14 w-full bg-media object-cover" />
            </Link>
          ))}
        </div>
      </Card>
      <Card i={2} tag={t('discover.hourTag')}><Chart height={130} label={t('discover.hourTag')} option={hours} /></Card>
      <Card i={3} tag={t('discover.members')}>
        <ul className="max-h-48 overflow-auto font-mono text-xs">
          {q.data?.members.map((x) => <li key={x.id}><Link to={`/obs/${x.id}`} viewTransition className="flex justify-between border-b border-hairline py-1 hover:bg-plane"><span>{x.id}</span><span>{siteName(x.site_id)} · {date(x.recorded_at)} {time(x.recorded_at)}</span></Link></li>)}
        </ul>
      </Card>
    </div>
  );
}
