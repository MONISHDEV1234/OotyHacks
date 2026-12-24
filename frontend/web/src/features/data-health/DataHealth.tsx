import { useQuery } from '@tanstack/react-query';
import { ArrowRight, Check, CircleCheck, Info, OctagonAlert, TriangleAlert } from 'lucide-react';
import type { CSSProperties } from 'react';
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
      <PageTitle title={t('nav.data')} sub={t('data.sub')} />
      <Query q={q}>{(d) => <Report d={d} />}</Query>
    </div>
  );
}

const words = (s: string) => s.replaceAll('_', ' ').toLowerCase().replace(/^\w/, (c) => c.toUpperCase());

function Report({ d }: { d: Data }) {
  const { t } = useTranslation();
  const sum = (k: 'files' | 'duplicates_removed' | 'quarantined') => d.sources.reduce((a, x) => a + (k === 'files' ? x.files || x.rows || 0 : x[k]), 0);
  return (
    <div className="space-y-10">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-8 lg:grid-cols-4">
        {([['data.total', sum('files')], ['data.sources', d.sources.length], ['data.dupes', sum('duplicates_removed')], ['data.quarantined', sum('quarantined')]] as const).map(([k, n], i) => (
          <div key={k} className="rise flex flex-col border-l border-hairline pl-5" style={{ '--i': i } as CSSProperties}>
            <dd className="text-[clamp(2.25rem,3.6vw,3.5rem)] font-semibold leading-none tracking-[-0.05em]">{count(n)}</dd><dt className="mt-2.5 text-ink-2">{t(k)}</dt>
          </div>
        ))}
      </dl>
      <div className="space-y-4">
        {d.intake_stages && (
          <Card title={t('data.intake')}>
            <ol className="flex flex-wrap items-center gap-2">
              {d.intake_stages.map((s, i) => (
                <li key={s.stage} className="flex items-center gap-2">
                  <span className={`flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm ${s.status === 'done' ? 'bg-brand-700/18 text-brand-300' : s.status === 'running' ? 'pulse-hi bg-surface-3 ring-1 ring-brand-700' : 'bg-surface-3 text-ink-2'}`}>
                    {s.status === 'done' && <Check size={14} aria-hidden />}{words(s.stage)}: {t(`intake.stage.${s.status}`, s.status)}{s.seconds ? `, ${s.seconds} s` : ''}
                  </span>
                  {i < d.intake_stages!.length - 1 && <ArrowRight size={14} className="text-axis" aria-hidden />}
                </li>
              ))}
            </ol>
          </Card>
        )}
        <Card i={1} title={t('data.perSource')} sub={t('data.perSourceSub')} flush>
          <div className="overflow-x-auto">
            <table className="grid-table min-w-[60rem]">
              <thead><tr>{['source', 'amount', 'missing', 'dupes', 'names', 'labels', 'quarantined', 'state'].map((h, i) => <th key={h} className={i === 0 ? '' : i < 7 ? 'text-right' : 'pl-5'}>{t(`data.${h}`)}</th>)}</tr></thead>
              <tbody>
                {d.sources.map((s) => {
                  const Icon = STATUS[s.status], num = (v: number) => <td className={`text-right ${v ? '' : 'text-ink-3'}`}>{count(v)}</td>;
                  return (
                    <tr key={s.id}>
                      <td><span className="block font-medium">{s.name}</span><span className="block text-[13px] text-ink-3">{s.licence}</span></td>
                      <td className="whitespace-nowrap text-right"><b className="font-semibold">{count(s.files || s.rows || 0)}</b> <span className="text-[13px] text-ink-3">{t(s.files || !s.rows ? 'data.files' : 'data.rows')}</span></td>
                      <td><span className="flex items-center justify-end gap-3"><span className="h-1 w-14 overflow-hidden rounded-full bg-surface-3"><span className={`block h-full rounded-full ${s.missing_pct >= 15 ? 'bg-status-warning' : 'bg-brand-700'}`} style={{ width: `${Math.min(100, s.missing_pct)}%` }} /></span><span className={`w-9 text-right ${s.missing_pct ? '' : 'text-ink-3'}`}>{pct(s.missing_pct / 100)}</span></span></td>
                      {num(s.duplicates_removed)}{num(s.name_flags)}{num(s.label_issues)}{num(s.quarantined)}
                      <td className="!pl-5"><span className="flex items-center gap-2 whitespace-nowrap"><Icon size={17} aria-hidden style={{ color: `var(--color-status-${s.status})` }} />{t(`data.status.${s.status}`)}</span></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
        <div className="grid items-start gap-4 xl:grid-cols-[2fr_1fr]">
          <Card i={2} title={t('data.flags')} sub={t('data.flagsSub')} flush>
            <div className="overflow-x-auto">
              <table className="grid-table">
                <thead><tr><th>{t('data.sourceName')}</th><th>{t('data.matched')}</th><th>{t('data.match')}</th><th>{t('data.note')}</th></tr></thead>
                <tbody>{d.name_flags.map((f) => <tr key={f.source_name}><td className="italic">{f.source_name}</td><td className="font-medium italic">{f.matched}</td><td><span className="chip">{words(f.match_type)}</span></td><td className="text-ink-2">{f.note.replace(/^\w/, (c) => c.toUpperCase())}</td></tr>)}</tbody>
              </table>
            </div>
          </Card>
          {d.adaption_quality && (
            <Card i={3} title={d.adaption_quality.metric} sub={t('data.adaptionSub')}>
              <div className="space-y-5">
                {(['before', 'after'] as const).map((k, i) => {
                  const v = share(d.adaption_quality![k]);
                  return (
                    <div key={k}>
                      <p className="flex items-baseline justify-between"><span className="text-ink-2">{t(`data.${k}`)}</span><span className={`font-semibold tracking-[-0.035em] ${i ? 'text-[1.75rem] leading-none' : 'text-lg'}`}>{pct(v)}</span></p>
                      <span className="mt-2 block h-2.5 overflow-hidden rounded-full bg-surface-3"><span className={`grow-x block h-full rounded-full ${i ? 'bg-brand-700' : 'bg-ink-3'}`} style={{ width: pct(v), '--i': i * 6 } as CSSProperties} /></span>
                    </div>
                  );
                })}
              </div>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
