import { useQuery } from '@tanstack/react-query';
import { ArrowRight, Check, CircleCheck, Info, OctagonAlert, TriangleAlert } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Card, PageTitle } from '@/components/ui/layout';
import { Query } from '@/components/ui/states';
import { api } from '@/lib/api';
import { count, pct } from '@/lib/format';
import type { DataHealth as Data } from '@/lib/types';

const share = (v: number) => Math.min(1, Math.max(0, v > 1 ? v / 100 : v));

const STATUS = { good: CircleCheck, warning: Info, serious: TriangleAlert, critical: OctagonAlert };

export default function DataHealth() {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ['/data-health'], queryFn: () => api.get<Data>('/data-health'), refetchInterval: 5000 });
  return (
    <div>
      <PageTitle tag={t('data.tag')} title={t('nav.data')} sub={t('data.sub')} />
      <Query q={q}>{(d) => <Report d={d} />}</Query>
    </div>
  );
}

function Report({ d }: { d: Data }) {
  const { t } = useTranslation();
  return (
    <div className="space-y-4">
      {d.intake_stages && (
        <Card tag={t('data.intake')}>
          <ol className="flex flex-wrap items-center gap-2">
            {d.intake_stages.map((s, i) => (
              <li key={s.stage} className="flex items-center gap-2">
                <span className={`flex items-center gap-1.5 rounded-full border px-3 py-1 font-mono text-xs ${s.status === 'done' ? 'border-brand-700 bg-mist' : s.status === 'running' ? 'pulse-hi border-brand-700' : 'border-dashed border-axis text-ink-2'}`}>
                  {s.status === 'done' && <Check size={12} />}{s.stage} · {t(`intake.stage.${s.status}`, s.status)}{s.seconds ? ` · ${s.seconds}s` : ''}
                </span>
                {i < d.intake_stages!.length - 1 && <ArrowRight size={12} className="text-axis" />}
              </li>
            ))}
          </ol>
        </Card>
      )}
      <div className="grid gap-4 [grid-template-columns:repeat(auto-fit,minmax(15rem,1fr))]">
        {d.sources.map((s, i) => {
          const Icon = STATUS[s.status];
          return (
            <article key={s.id} className="card rise p-4" style={{ ['--i' as string]: i }}>
              <header className="flex items-start justify-between gap-2">
                <h2 className="font-semibold leading-tight">{s.name}</h2>
                <span className="flex shrink-0 items-center gap-1 text-xs"><Icon size={15} style={{ color: `var(--color-status-${s.status})` }} />{t(`data.status.${s.status}`)}</span>
              </header>
              <p className="my-1 text-2xl font-semibold tracking-tight">{count(s.files || s.rows || 0)} <span className="tag">{t(s.files || !s.rows ? 'data.files' : 'data.rows')}</span></p>
              <dl className="grid grid-cols-[1fr_auto] gap-x-2 text-xs">
                {([['missing', pct(s.missing_pct / 100)], ['dupes', count(s.duplicates_removed)], ['names', s.name_flags], ['labels', s.label_issues], ['quarantined', s.quarantined]] as const).map(([k, v]) => (
                  <div key={k} className="contents"><dt className="text-ink-2">{t(`data.${k}`)}</dt><dd className="text-right font-mono">{v}</dd></div>
                ))}
              </dl>
              <p className="tag mt-2 truncate" title={s.licence}>{s.licence}</p>
            </article>
          );
        })}
      </div>
      <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
        <Card i={2} tag={t('data.flags')}>
          <table className="w-full text-left">
            <thead><tr className="tag border-b border-axis"><th className="py-1">{t('data.sourceName')}</th><th>{t('data.matched')}</th><th>{t('data.match')}</th><th>{t('data.note')}</th></tr></thead>
            <tbody>{d.name_flags.map((f) => <tr key={f.source_name} className="border-b border-hairline align-top"><td className="py-1.5 pr-2 italic">{f.source_name}</td><td className="pr-2 italic">{f.matched}</td><td className="pr-2 font-mono text-xs">{f.match_type}</td><td className="text-ink-2">{f.note}</td></tr>)}</tbody>
          </table>
        </Card>
        {d.adaption_quality && (
          <Card i={3} tag={t('data.adaption')} title={d.adaption_quality.metric}>
            {(['before', 'after'] as const).map((k, i) => {
              const v = share(d.adaption_quality![k]);
              return (
                <div key={k} className="mb-2">
                  <p className="flex justify-between text-xs"><span>{t(`data.${k}`)}</span><span className="font-mono">{pct(v)}</span></p>
                  <span className="block h-4 overflow-hidden rounded-full bg-hairline"><span className="grow-x block h-full rounded-full bg-brand-700" style={{ width: pct(v), ['--i' as string]: i * 6 }} /></span>
                </div>
              );
            })}
          </Card>
        )}
      </div>
    </div>
  );
}
