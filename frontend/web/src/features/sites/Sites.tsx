import { ArrowRight, MapPin } from 'lucide-react';
import { useMemo, type CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { PageTitle } from '@/components/ui/layout';
import { EmptyState, Query, Skeleton } from '@/components/ui/states';
import { BUCKET, BUCKETS } from '@/lib/buckets';
import { count, date, metres } from '@/lib/format';
import { useAllObservations, useApi } from '@/lib/hooks';
import type { Bucket, ObservationSummary, Overview as Data, Site } from '@/lib/types';

interface SiteStats { site: Site; buckets: Record<Bucket, number>; total: number; nights: number; last?: string }

/** Every recording site, highest first: how much it heard, of what kind, and over how many nights. */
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
  const stats = useMemo(() => {
    const by = new Map<string, ObservationSummary[]>();
    for (const r of rows) by.set(r.site_id, [...(by.get(r.site_id) ?? []), r]);
    return [...sites].sort((a, b) => b.elevation_m - a.elevation_m).map((site): SiteStats => {
      const mine = by.get(site.id) ?? [];
      const buckets = Object.fromEntries(BUCKETS.map((b) => [b, mine.filter((r) => r.bucket === b).length])) as Record<Bucket, number>;
      const times = mine.map((r) => r.recorded_at).sort();
      return { site, buckets, total: mine.length, nights: new Set(times.map((x) => x.slice(0, 10))).size, last: times.at(-1) };
    });
  }, [sites, rows]);
  if (!stats.length) return <EmptyState title={t('sites.empty')} />;
  return (
    <>
      <ul className="mb-5 flex flex-wrap gap-x-5 gap-y-1.5" aria-label={t('sites.legend')}>
        {BUCKETS.map((b) => (
          <li key={b} className="flex items-center gap-1.5 text-ink-2">
            <span className="size-2.5 rounded-full" style={{ background: BUCKET[b].light }} aria-hidden />{t(BUCKET[b].labelKey)}
          </li>
        ))}
      </ul>
      <ol className="grid gap-4 lg:grid-cols-2">
        {stats.map((s, i) => <SiteCard key={s.site.id} s={s} i={i} />)}
      </ol>
    </>
  );
}

function SiteCard({ s, i }: { s: SiteStats; i: number }) {
  const { t } = useTranslation();
  const split = BUCKETS.map((b) => `${t(BUCKET[b].labelKey)} ${s.buckets[b]}`).join(', ');
  return (
    <li className="rise" style={{ '--i': i } as CSSProperties}>
      <Link to={`/feed?site=${s.site.id}`} viewTransition className="card press group block p-5 hover:bg-mist">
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
              {BUCKETS.map((b) => <span key={b}>{t(BUCKET[b].labelKey)} {count(s.buckets[b])}</span>)}
            </p>
          </div>
        )}
      </Link>
    </li>
  );
}
