import type { CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import { Card, PageTitle } from '@/components/ui/layout';
import { Query, Skeleton } from '@/components/ui/states';
import { count } from '@/lib/format';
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

/** The counts, then every observation as one dot, grouped by bucket, night or site. */
export default function Observations() {
  const { t } = useTranslation();
  const q = useApi<Data>('/overview');
  const all = useAllObservations();
  const fallback = <div className="space-y-6"><Skeleton className="h-24" /><Skeleton className="h-96" /></div>;
  return (
    <>
      <PageTitle title={t('nav.observations')} sub={t('observations.sub')} />
      {all.error ? <Query q={all}>{() => null}</Query>
        : <Query q={q} fallback={fallback}>{(d) => (all.data ? <Board d={d} rows={all.data} /> : fallback)}</Query>}
    </>
  );
}

function Board({ d, rows }: { d: Data; rows: ObservationSummary[] }) {
  const { t } = useTranslation();
  const unfamiliar = rows.filter((r) => r.bucket === 'unfamiliar').length;
  const top = d.top_priorities[0]?.priority.score ?? 0;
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
    </div>
  );
}
