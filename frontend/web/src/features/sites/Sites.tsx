import { ArrowRight, MapPin } from 'lucide-react';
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
      <Card title={t('sites.skyline')} className="mb-4"
        aside={<div className="flex items-center gap-3"><span className="text-ink-2">{t('sites.sort')}</span><div className="seg" role="group" aria-label={t('sites.sort')}>{(Object.keys(SORTS) as Sort[]).map((k) => <button key={k} aria-pressed={k === sort} onClick={() => setSort(k)}>{t(`sites.by.${k}`)}</button>)}</div></div>}>
        <Skyline stats={stats} onPick={show} />
      </Card>
      <ol ref={list} className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {stats.map((s, i) => <SiteCard key={s.site.id} s={s} i={i} />)}
      </ol>
    </>
  );
}

/** One stem per site, as tall as the site is high, in the order the cards below are in. Sorting moves the same stems. */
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
  const H = 190, high = Math.max(...stats.map((s) => s.site.elevation_m)), top = Math.ceil(high / 500) * 500, most = Math.max(...stats.map((s) => s.total));
  const lines = Array.from({ length: Math.floor(top / 1000) + 1 }, (_, i) => i * 1000);
  const step = (W - 48) / stats.length, y = (m: number) => (m / top) * (H - 24);
  const at = stats.findIndex((s) => s.site.id === hover), h = stats[at];
  return (
    <div>
      <div ref={wrap} className="relative" style={{ height: H }} role="group" aria-label={t('sites.skylineAria', { n: stats.length, low: metres(Math.min(...stats.map((s) => s.site.elevation_m))), high: metres(high) })} onMouseLeave={() => setHover(null)}>
        {lines.map((m) => (
          <div key={m} className="absolute inset-x-0 border-t border-hairline" style={{ bottom: y(m) }}><span className="absolute -top-2 right-0 bg-surface-1 pl-2 text-[11px] tabular-nums text-ink-2">{metres(m)}</span></div>
        ))}
        {W > 0 && [...stats].sort((a, b) => a.site.id.localeCompare(b.site.id)).map((s) => {
          const i = stats.indexOf(s), size = 7 + Math.sqrt(s.total / most) * 17, on = hover === s.site.id;
          return (
            <button key={s.site.id} type="button" onClick={() => onPick(s.site.id)} onMouseEnter={() => setHover(s.site.id)} onFocus={() => setHover(s.site.id)} onBlur={() => setHover(null)}
              aria-label={`${s.site.name}, ${metres(s.site.elevation_m)}, ${t('sites.observations')} ${count(s.total)}`}
              className="absolute bottom-0 left-0 transition-transform duration-700 ease-[cubic-bezier(.2,.7,.2,1)]" style={{ width: step, height: H, transform: `translateX(${i * step}px)` }}>
              <span className={`stem absolute bottom-0 left-1/2 block w-px -translate-x-1/2 origin-bottom transition-colors duration-200 ${on ? 'bg-ink-1' : 'bg-linear-to-t from-transparent to-brand-700/70'}`} style={{ height: Math.max(2, y(s.site.elevation_m)), '--i': i } as CSSProperties} />
              <span className="stamp absolute left-1/2 block -translate-x-1/2 translate-y-1/2" style={{ bottom: Math.max(2, y(s.site.elevation_m)), animationDelay: `${300 + i * 14}ms` }}>
                <span className={`block rounded-full border transition-colors duration-200 ${on ? 'border-ink-1 bg-ink-1' : 'border-brand-700 bg-brand-700/25'}`} style={{ width: size, height: size }} />
              </span>
            </button>
          );
        })}
        {h && (
          <div className="pointer-events-none absolute z-10 -translate-x-1/2 whitespace-nowrap rounded-xl border border-hairline bg-surface-1 px-3 py-2 shadow-[0_8px_24px_rgb(0_0_0/.45)]"
            style={{ left: Math.min(W - 110, Math.max(110, (at + 0.5) * step)), bottom: Math.min(H - 58, y(h.site.elevation_m) + 20) }}>
            <p className="font-medium">{h.site.name} <span className="font-normal tabular-nums text-ink-2">{metres(h.site.elevation_m)}</span></p>
            <p className="text-xs tabular-nums text-ink-2">{t('sites.seen', { n: count(h.total) })} · {t('sites.share', { p: pct(share(h)) })}</p>
          </div>
        )}
      </div>
      <p className="mt-3 text-ink-2">{t('sites.skylineNote')}</p>
    </div>
  );
}

function SiteCard({ s, i }: { s: SiteStats; i: number }) {
  const { t } = useTranslation();
  const split = BUCKETS.map((b) => `${t(BUCKET[b].labelKey)} ${s.buckets[b]}`).join(', ');
  return (
    <li id={s.site.id} data-flip={s.site.id} className="rise rounded-card" style={{ '--i': Math.min(i, 9) } as CSSProperties}>
      <Link to={`/feed?site=${s.site.id}`} viewTransition className="card card-live press group block h-full p-5 hover:bg-mist">
        <div className="flex items-start gap-3">
          <MapPin size={18} className="mt-0.5 shrink-0 text-brand-700" aria-hidden />
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-[15px] font-semibold">{s.site.name}</h2>
            <p className="mt-0.5 text-ink-2 tabular-nums">{metres(s.site.elevation_m)}</p>
          </div>
          <span className="flex items-center gap-1 text-ink-2 transition-colors group-hover:text-ink-1">
            {t('sites.open')}<ArrowRight size={14} className="transition-transform duration-200 group-hover:translate-x-0.5" aria-hidden />
          </span>
        </div>
        <dl className="mt-4 grid grid-cols-3 gap-3">
          <div><dt className="tag">{t('sites.observations')}</dt><dd className="mt-0.5 text-xl font-semibold tabular-nums">{count(s.total)}</dd></div>
          <div><dt className="tag">{t('sites.nights')}</dt><dd className="mt-0.5 text-xl font-semibold tabular-nums">{count(s.nights)}</dd></div>
          <div><dt className="tag">{t('sites.last')}</dt><dd className="mt-1.5 tabular-nums">{s.last ? date(s.last) : '—'}</dd></div>
        </dl>
        {s.total > 0 && (
          <div className="mt-4">
            <div className="flex h-2 gap-[2px]" role="img" aria-label={t('sites.splitAria', { split })}>
              {BUCKETS.filter((b) => s.buckets[b]).map((b) => (
                <span key={b} className="h-full rounded-[3px] first:rounded-l-full last:rounded-r-full" title={`${t(BUCKET[b].labelKey)}: ${s.buckets[b]}`}
                  style={{ flexGrow: s.buckets[b], background: BUCKET[b].light }} />
              ))}
            </div>
            <p className="mt-2 flex flex-wrap gap-x-4 gap-y-0.5 text-xs text-ink-2 tabular-nums">
              {BUCKETS.map((b) => <span key={b} className="flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: BUCKET[b].light }} aria-hidden />{t(BUCKET[b].labelKey)} {count(s.buckets[b])}</span>)}
            </p>
          </div>
        )}
      </Link>
    </li>
  );
}
