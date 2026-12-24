import { ArrowRight } from 'lucide-react';
import { useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { Card, PageTitle } from '@/components/ui/layout';
import { EmptyState, Query, Skeleton } from '@/components/ui/states';
import { BUCKET, BUCKETS } from '@/lib/buckets';
import { count, date, metres, pct } from '@/lib/format';
import { reducedMotion, useAllObservations, useApi, useFlip } from '@/lib/hooks';
import type { Bucket, ObservationSummary, Overview as Data, Site } from '@/lib/types';

type Sort = 'height' | 'most' | 'unfamiliar';
const share = (s: SiteStats) => (s.total ? s.buckets.unfamiliar / s.total : 0);
const SORTS: Record<Sort, (a: SiteStats, b: SiteStats) => number> = {
  height: (a, b) => b.site.elevation_m - a.site.elevation_m,
  most: (a, b) => b.total - a.total || SORTS.height(a, b),
  unfamiliar: (a, b) => share(b) - share(a) || b.total - a.total,
};

interface SiteStats { site: Site; buckets: Record<Bucket, number>; total: number; nights: number; last?: string }

/** Every recording site: a skyline by height, then how much each heard, of what kind, and over how many nights. */
export default function Sites() {
  const { t } = useTranslation();
  const q = useApi<Data>('/overview');
  const all = useAllObservations();
  const fallback = <div className="grid gap-4 lg:grid-cols-2">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-44" />)}</div>;
  return (
    <>
      <PageTitle title={t('nav.sites')} sub={t('sites.sub')} />
      {all.error ? <Query q={all}>{() => null}</Query>
        : <Query q={q} fallback={fallback}>{(d) => (all.data ? <Grid sites={d.sites} rows={all.data} /> : fallback)}</Query>}
    </>
  );
}

function Grid({ sites, rows }: { sites: Site[]; rows: ObservationSummary[] }) {
  const { t } = useTranslation();
  const [sort, setSort] = useState<Sort>('height');
  const all = useMemo(() => {
    const by = new Map<string, ObservationSummary[]>();
    for (const r of rows) by.set(r.site_id, [...(by.get(r.site_id) ?? []), r]);
    return sites.map((site): SiteStats => {
      const mine = by.get(site.id) ?? [];
      const buckets = Object.fromEntries(BUCKETS.map((b) => [b, mine.filter((r) => r.bucket === b).length])) as Record<Bucket, number>;
      const times = mine.map((r) => r.recorded_at).sort();
      return { site, buckets, total: mine.length, nights: new Set(times.map((x) => x.slice(0, 10))).size, last: times.at(-1) };
    });
  }, [sites, rows]);
  const stats = useMemo(() => [...all].sort(SORTS[sort]), [all, sort]);
  const list = useFlip<HTMLOListElement>(stats.map((s) => s.site.id).join());
  if (!stats.length) return <EmptyState title={t('sites.empty')} />;
  const show = (id: string) => {
    const el = document.getElementById(id);
    el?.scrollIntoView({ block: 'center', behavior: reducedMotion() ? 'auto' : 'smooth' });
    el?.querySelector('a')?.focus({ preventScroll: true });
    el?.classList.remove('pulse-hi'); void el?.offsetWidth; el?.classList.add('pulse-hi');
  };
  return (
    <>
      <Card title={t('sites.skyline')} sub={t('sites.skylineNote')} className="mb-10"
        aside={<div className="flex max-w-full items-center gap-3"><span className="text-ink-2 max-sm:hidden">{t('sites.sort')}</span><div className="seg" role="group" aria-label={t('sites.sort')}>{(Object.keys(SORTS) as Sort[]).map((k) => <button key={k} aria-pressed={k === sort} onClick={() => setSort(k)}>{t(`sites.by.${k}`)}</button>)}</div></div>}>
        <Skyline stats={stats} onPick={show} />
      </Card>
      <ul className="mb-4 flex flex-wrap gap-x-6 gap-y-1.5 text-ink-2" aria-hidden>
        {BUCKETS.map((b) => <li key={b} className="flex items-center gap-2"><span className="size-2.5 rounded-full" style={{ background: BUCKET[b].light }} />{t(BUCKET[b].labelKey)}</li>)}
      </ul>
      <ol ref={list} className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {stats.map((s, i) => <SiteCard key={s.site.id} s={s} i={i} sort={sort} />)}
      </ol>
    </>
  );
}

/** The sites as a mountain range: one peak each, as tall as the site is high, in the order the cards below are in. Sorting moves the same peaks. */
function Skyline({ stats, onPick }: { stats: SiteStats[]; onPick: (id: string) => void }) {
  const { t } = useTranslation();
  const [hover, setHover] = useState<string | null>(null);
  const wrap = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(0);
  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setW(e!.contentRect.width));
    ro.observe(wrap.current!);
    return () => ro.disconnect();
  }, []);
  const H = 250, high = Math.max(...stats.map((s) => s.site.elevation_m)), top = Math.ceil(high / 500) * 500, most = Math.max(...stats.map((s) => s.total));
  const lines = Array.from({ length: Math.floor(top / 1000) + 1 }, (_, i) => i * 1000);
  // peaks overlap a little; the outer two keep half a step of room so they stay inside the panel
  const step = (W - 68) / (stats.length + 0.9), x = (i: number) => (i + 0.95) * step, y = (m: number) => (m / top) * (H - 26), half = Math.max(16, step * 0.95), named = step >= 100;
  const at = stats.findIndex((s) => s.site.id === hover), h = stats[at];
  return (
    <div>
      <div ref={wrap} className="relative" style={{ height: H }} role="group" aria-label={t('sites.skylineAria', { n: stats.length, low: metres(Math.min(...stats.map((s) => s.site.elevation_m))), high: metres(high) })} onMouseLeave={() => setHover(null)}>
        {lines.map((m) => (
          <div key={m} className={`absolute left-0 right-[4.25rem] border-t ${m ? 'border-hairline' : 'border-axis'}`} style={{ bottom: y(m) }}><span className="absolute -right-[4.25rem] -top-2.5 whitespace-nowrap text-xs text-ink-3">{metres(m)}</span></div>
        ))}
        {W > 0 && (
          <svg width={W} height={H} className="absolute inset-0 overflow-visible" aria-hidden>
            <defs><linearGradient id="peak" x1="0" y1="0" x2="0" y2={H} gradientUnits="userSpaceOnUse"><stop offset="0" stopColor="var(--color-brand-700)" stopOpacity=".5" /><stop offset="1" stopColor="var(--color-brand-700)" stopOpacity=".02" /></linearGradient></defs>
            {[...stats].sort((a, b) => a.site.id.localeCompare(b.site.id)).map((s) => {
              const i = stats.indexOf(s), on = hover === s.site.id, p = H - y(s.site.elevation_m);
              return (
                <g key={s.site.id} className="transition-transform duration-700 ease-out-soft" style={{ transform: `translateX(${x(i)}px)` }}>
                  <path className="stem transition-[fill-opacity,stroke] duration-200" style={{ transformOrigin: `0 ${H}px`, '--i': i * 4 } as CSSProperties} vectorEffect="non-scaling-stroke"
                    d={`M${-half} ${H}C${-half * 0.42} ${H} ${-half * 0.3} ${p} 0 ${p}S${half * 0.42} ${H} ${half} ${H}`} fill="url(#peak)" fillOpacity={h && !on ? 0.45 : 1} stroke={on ? 'var(--color-ink-1)' : 'color-mix(in oklab, var(--color-brand-700) 62%, transparent)'} strokeWidth={1.5} />
                  <circle className="stamp" style={{ transformBox: 'fill-box', transformOrigin: 'center', animationDelay: `${450 + i * 40}ms` }} cy={p} r={3 + Math.sqrt(s.total / most) * 5.5} fill={on ? 'var(--color-ink-1)' : 'var(--color-brand-700)'} stroke="var(--color-surface-1)" strokeWidth={3} />
                </g>
              );
            })}
          </svg>
        )}
        {/* the click targets: one full-height column per site */}
        {W > 0 && stats.map((s, i) => (
          <button key={s.site.id} type="button" onClick={() => onPick(s.site.id)} onMouseEnter={() => setHover(s.site.id)} onFocus={() => setHover(s.site.id)} onBlur={() => setHover(null)}
            aria-label={`${s.site.name}, ${metres(s.site.elevation_m)}, ${t('sites.observations')} ${count(s.total)}`} className="absolute inset-y-0 rounded-md" style={{ left: x(i) - step / 2, width: step }} />
        ))}
        {h && (
          <div className="pop pointer-events-none absolute z-10 -translate-x-1/2 whitespace-nowrap px-3.5 py-2.5"
            style={{ left: Math.min(W - 120, Math.max(120, x(at))), bottom: Math.min(H - 62, y(h.site.elevation_m) + 18) }}>
            <p className="font-medium">{h.site.name}</p>
            <p className="text-[13px] text-ink-2">{metres(h.site.elevation_m)} · {t('sites.seen', { n: count(h.total) })} · {t('sites.share', { p: pct(share(h)) })}</p>
          </div>
        )}
      </div>
      {named && (
        <div className="relative mt-3 h-10" aria-hidden>
          {[...stats].sort((a, b) => a.site.id.localeCompare(b.site.id)).map((s) => (
            <p key={s.site.id} className={`absolute top-0 line-clamp-2 px-1.5 text-center text-[13px] leading-tight transition-[transform,color] duration-700 ease-out-soft ${hover === s.site.id ? 'text-ink-1' : 'text-ink-2'}`} style={{ width: step, transform: `translateX(${x(stats.indexOf(s)) - step / 2}px)` }}>{s.site.name}</p>
          ))}
        </div>
      )}
    </div>
  );
}

/** One site: its name and height, how much it recorded, and how that was sorted. The colours are named once, above the cards. */
function SiteCard({ s, i, sort }: { s: SiteStats; i: number; sort: Sort }) {
  const { t } = useTranslation();
  const split = BUCKETS.map((b) => `${t(BUCKET[b].labelKey)} ${s.buckets[b]}`).join(', ');
  return (
    <li id={s.site.id} data-flip={s.site.id} className="rise rounded-card" style={{ '--i': Math.min(i, 9) } as CSSProperties}>
      <Link to={`/feed?site=${s.site.id}`} viewTransition className="card card-live press group flex h-full flex-col p-5">
        <div className="flex items-start justify-between gap-3">
          <h2 className="text-[1.0625rem] font-semibold leading-snug tracking-[-0.012em]">{s.site.name}</h2>
          <ArrowRight size={17} className="mt-1 shrink-0 text-ink-3 transition-[transform,color] duration-200 group-hover:translate-x-0.5 group-hover:text-ink-1" aria-hidden />
        </div>
        <p className="mt-0.5 text-ink-2">{metres(s.site.elevation_m)}{sort === 'unfamiliar' && ` · ${t('sites.share', { p: pct(share(s)) })}`}</p>
        <p className="mt-auto flex items-baseline gap-2 pt-6"><span className="text-[2rem] font-semibold leading-none tracking-[-0.045em]">{count(s.total)}</span><span className="text-ink-2">{t('sites.observations').toLowerCase()}</span></p>
        {s.total > 0 && (
          <div role="img" aria-label={t('sites.splitAria', { split })}>
            <div className="mt-4 flex h-2 gap-[3px]">
              {BUCKETS.filter((b) => s.buckets[b]).map((b) => <span key={b} className="h-full rounded-full" title={`${t(BUCKET[b].labelKey)}: ${s.buckets[b]}`} style={{ flexGrow: s.buckets[b], background: BUCKET[b].light }} />)}
            </div>
            <p className="mt-2.5 flex gap-4 text-[13px] tabular-nums text-ink-2">
              {BUCKETS.map((b) => <span key={b} className="flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: BUCKET[b].light }} />{count(s.buckets[b])}</span>)}
            </p>
          </div>
        )}
        <p className="mt-4 border-t border-hairline pt-3 text-[13px] text-ink-2">{t('sites.nightsN', { n: count(s.nights) })}{s.last && ` · ${t('sites.lastOn', { d: date(s.last) })}`}</p>
      </Link>
    </li>
  );
}
