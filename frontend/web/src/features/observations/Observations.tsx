import type { CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import { PageTitle } from '@/components/ui/layout';
import { Query, Skeleton } from '@/components/ui/states';
import { count } from '@/lib/format';
import { useAllObservations, useApi, useCountUp } from '@/lib/hooks';
import type { ObservationSummary, Overview as Data } from '@/lib/types';
import { Field } from './Field';

/** Numbers that open a page: large, on the page itself, each with its name under it. */
function Stat({ label, value, i }: { label: string; value: number; i: number }) {
  const shown = useCountUp(value, 1400);
  return (
    <div className="rise border-l border-hairline pl-5" style={{ '--i': i + 1 } as CSSProperties}>
      <dd className="text-[clamp(2.25rem,3.6vw,3.5rem)] font-semibold leading-none tracking-[-0.05em]">{count(Math.round(shown))}</dd>
      <dt className="mt-2.5 text-ink-2">{label}</dt>
    </div>
  );
}

/** The counts, then every observation as one dot, grouped by bucket, night or site. */
export default function Observations() {
  const { t } = useTranslation();
  const q = useApi<Data>('/overview');
  const all = useAllObservations();
  const fallback = <div className="space-y-10"><Skeleton className="h-20" /><Skeleton className="h-[30rem]" /></div>;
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
  return (
    <div className="space-y-10">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-8 lg:grid-cols-4 [&>div]:flex [&>div]:flex-col" data-story="kpi-row">
        <Stat i={0} label={t('nav.observations')} value={d.processed} />
        <Stat i={1} label={t('kpi.unfamiliarObs')} value={unfamiliar} />
        <Stat i={2} label={t('kpi.clusters')} value={d.new_clusters} />
        <Stat i={3} label={t('kpi.sites')} value={d.sites.length} />
      </dl>
      <Field rows={rows} sites={d.sites} />
    </div>
  );
}
