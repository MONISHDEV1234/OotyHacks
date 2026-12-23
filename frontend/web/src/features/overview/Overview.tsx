import { ArrowRight } from 'lucide-react';
import type { CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { PriorityPill } from '@/components/evidence/badges';
import { Card, PageTitle } from '@/components/ui/layout';
import { Query, Skeleton } from '@/components/ui/states';
import { count, metres } from '@/lib/format';
import { useAllObservations, useApi, useCountUp } from '@/lib/hooks';
import type { ObservationSummary, Overview as Data } from '@/lib/types';
import { Field } from './Field';

function Stat({ label, value, i }: { label: string; value: number; i: number }) {
  const shown = useCountUp(value, 1400);
  return (
    <div className="rise min-w-[9rem] flex-1 px-6 py-5" style={{ '--i': i + 1 } as CSSProperties}>
      <p className="text-[2rem] font-semibold leading-none tracking-[-0.04em] tabular-nums">{count(Math.round(shown))}</p>
      <p className="mt-2 text-ink-2">{label}</p>
    </div>
  );
}

/** The numbers at a glance: KPIs, every observation as a dot, where to look first, and the busiest sites. */
export default function Overview() {
  const { t } = useTranslation();
  const q = useApi<Data>('/overview');
  const all = useAllObservations();
  const fallback = <div className="space-y-6"><Skeleton className="h-24" /><Skeleton className="h-96" /></div>;
  return (
    <>
      <PageTitle title={t('nav.overview')} sub={t('overview.sub')} />
      {all.error ? <Query q={all}>{() => null}</Query>
        : <Query q={q} fallback={fallback}>{(d) => (all.data ? <Board d={d} rows={all.data} /> : fallback)}</Query>}
    </>
  );
}

function Board({ d, rows }: { d: Data; rows: ObservationSummary[] }) {
  const { t } = useTranslation();
  const unfamiliar = rows.filter((r) => r.bucket === 'unfamiliar').length;
  const top = d.top_priorities[0]?.priority.score ?? 0;
  const maxCount = Math.max(...d.sites.map((s) => s.count), 1);
  const busiest = [...d.sites].sort((a, b) => b.count - a.count).slice(0, 12);
  const sites = busiest.sort((a, b) => b.elevation_m - a.elevation_m);

  return (
    <div className="space-y-6">
      <div className="card flex flex-wrap divide-x divide-hairline px-1" data-story="kpi-row">
        <Stat i={0} label={t('kpi.processed')} value={d.processed} />
        <Stat i={1} label={t('kpi.unfamiliarObs')} value={unfamiliar} />
        <Stat i={2} label={t('kpi.clusters')} value={d.new_clusters} />
        <Stat i={3} label={t('kpi.priority')} value={top} />
        <Stat i={4} label={t('kpi.health')} value={d.data_health_score} />
      </div>

      <Card i={2} title={t('field.title')}><Field rows={rows} sites={d.sites} /></Card>

      <div className="grid gap-6 xl:grid-cols-12">
        <Card i={3} className="xl:col-span-7" title={t('overview.top')}>
          <ol>
            {d.top_priorities.map((p) => (
              <li key={p.id} className="border-t border-hairline first:border-t-0">
                <Link to={p.kind === 'cluster' ? `/discover/${p.ref_id}` : `/obs/${p.ref_id}`} viewTransition className="group -mx-2 flex items-center gap-4 rounded-lg px-2 py-3 transition-colors hover:bg-mist">
                  <span className="w-5 text-ink-2 tabular-nums">{p.rank}</span>
                  <span className="min-w-0 flex-1"><span className="block truncate font-medium">{p.title}</span><span className="block truncate text-ink-2">{p.why}</span></span>
                  <PriorityPill score={p.priority.score} />
                  <ArrowRight size={15} className="text-axis transition-all duration-200 group-hover:translate-x-0.5 group-hover:text-ink-1" />
                </Link>
              </li>
            ))}
          </ol>
        </Card>
        <Card i={4} className="xl:col-span-5" title={t('overview.sites')}>
          <ul>
            {sites.map((s, i) => (
              <li key={s.id} className="border-t border-hairline first:border-t-0">
                <Link to={`/feed?site=${s.id}`} viewTransition className="group -mx-2 grid grid-cols-[1fr_5rem_6rem] items-center gap-3 rounded-lg px-2 py-2.5 transition-colors hover:bg-mist">
                  <span className="truncate font-medium">{s.name}</span>
                  <span className="text-right tabular-nums text-ink-2">{metres(s.elevation_m)}</span>
                  <span className="h-1 rounded-full bg-mist"><span className="grow-x block h-full rounded-full bg-brand-700" style={{ width: `${(s.count / maxCount) * 100}%`, ['--i' as string]: i + 4 }} /></span>
                </Link>
              </li>
            ))}
          </ul>
          <p className="tag mt-3">{t('overview.sitesNote')}{d.sites.length > sites.length && ` · ${t('overview.sitesMore', { n: sites.length, all: d.sites.length })}`}</p>
        </Card>
      </div>
    </div>
  );
}
