import { useQueryClient } from '@tanstack/react-query';
import { ArrowDownWideNarrow, ArrowRight, ChevronDown, Download, StickyNote } from 'lucide-react';
import { Fragment, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { PRIORITY_PARTS, ScoreBreakdown } from '@/components/evidence/badges';
import { PageTitle } from '@/components/ui/layout';
import { EmptyState, Query, Skeleton } from '@/components/ui/states';
import { api } from '@/lib/api';
import { date, siteName, time } from '@/lib/format';
import { useAllObservations, useApi, useFlip } from '@/lib/hooks';
import type { InboxItem, InboxStatus, Overview } from '@/lib/types';

const STATUSES: InboxStatus[] = ['new', 'investigating', 'confirmed_known', 'candidate_new', 'artefact'];

function csv(rows: InboxItem[]) {
  const esc = (v: unknown) => { const s = String(v ?? ''); return `"${(/^[=+\-@]/.test(s) ? `'${s}` : s).replace(/"/g, '""')}"`; };
  const head = ['rank', 'kind', 'ref_id', 'title', 'score', ...PRIORITY_PARTS, 'status', 'note'];
  const body = rows.map((r) => [r.rank, r.kind, r.ref_id, r.title, r.priority.score, ...PRIORITY_PARTS.map((k) => r.priority[k]), r.status, r.note].map(esc).join(','));
  const url = URL.createObjectURL(new Blob([[head.join(','), ...body].join('\n')], { type: 'text/csv' }));
  Object.assign(document.createElement('a'), { href: url, download: 'inbox.csv' }).click();
  URL.revokeObjectURL(url);
}

export default function Inbox() {
  const { t } = useTranslation();
  const q = useApi<InboxItem[]>('/inbox');
  return (
    <Query q={q} fallback={<><PageTitle title={t('nav.inbox')} sub={t('inbox.sub')} /><Skeleton className="h-[34rem]" /></>}>
      {(rows) => (rows.length ? <Table rows={rows} /> : <><PageTitle title={t('nav.inbox')} sub={t('inbox.sub')} /><EmptyState title={t('inbox.empty')} /></>)}
    </Query>
  );
}

function Table({ rows }: { rows: InboxItem[] }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState<string | null>(null);
  const [byScore, setByScore] = useState(false);
  const [error, setError] = useState('');
  const [tab, setTab] = useState<InboxStatus | 'all'>('all');
  const kept = tab === 'all' ? rows : rows.filter((r) => r.status === tab);
  const shown = byScore ? [...kept].sort((a, b) => b.priority.score - a.priority.score) : kept;
  const all = useAllObservations().data, sites = useApi<Overview>('/overview').data?.sites;
  const about = useMemo(() => new Map(all?.map((o) => [o.id, o])), [all]);

  const body = useFlip<HTMLTableSectionElement>(shown.map((r) => r.id).join());

  const patch = (id: string, body: { status?: InboxStatus; note?: string }) => {
    const before = client.getQueryData<InboxItem[]>(['/inbox']);
    client.setQueryData<InboxItem[]>(['/inbox'], (xs) => xs?.map((x) => (x.id === id ? { ...x, ...body } : x)));
    api.patch(`/inbox/${id}`, body).then(() => setError('')).catch((e: Error) => { client.setQueryData(['/inbox'], before); setError(e.message); });
  };

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.defaultPrevented || (e.target as HTMLElement).matches('input,textarea,select,button,a')) return;
      const row = shown[active];
      if (e.key === 'j') setActive((a) => Math.min(shown.length - 1, a + 1));
      else if (e.key === 'k') setActive((a) => Math.max(0, a - 1));
      else if (e.key === 's' && row) patch(row.id, { status: STATUSES[(STATUSES.indexOf(row.status) + 1) % STATUSES.length] });
      else if (e.key === 'n' && row) { e.preventDefault(); setOpen(row.id); setTimeout(() => document.getElementById('note')?.focus()); }
      else if (e.key === 'Enter' && row) setOpen((o) => (o === row.id ? null : row.id));
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  });

  const where = (r: InboxItem) => {
    const o = about.get(r.ref_id);
    if (!o) return r.kind === 'cluster' ? `${t('inbox.kind.cluster')} ${r.ref_id}` : r.ref_id;
    return `${sites?.find((s) => s.id === o.site_id)?.name ?? siteName(o.site_id)} · ${date(o.recorded_at)}, ${time(o.recorded_at)}`;
  };
  const top = (r: InboxItem) => [...PRIORITY_PARTS].sort((a, b) => r.priority[b] - r.priority[a]).slice(0, 2);

  return (
    <div>
      <PageTitle title={t('nav.inbox')} sub={t('inbox.sub')}>
        <div className="flex flex-wrap gap-2">
          <button className={`btn ${byScore ? 'btn-on' : ''}`} aria-pressed={byScore} onClick={() => setByScore((v) => !v)}><ArrowDownWideNarrow size={16} aria-hidden />{t('inbox.rerank')}</button>
          <button className="btn" onClick={() => csv(shown)}><Download size={16} aria-hidden />{t('inbox.csv')}</button>
        </div>
      </PageTitle>
      {error && <p role="alert" className="mb-3 text-status-critical">{error}</p>}
      <div className="seg mb-4" role="group" aria-label={t('inbox.h.status')}>
        {(['all', ...STATUSES] as const).map((k) => {
          const n = k === 'all' ? rows.length : rows.filter((r) => r.status === k).length;
          return <button key={k} aria-pressed={tab === k} disabled={!n && tab !== k} onClick={() => { setTab(k); setActive(0); }}>{t(k === 'all' ? 'inbox.all' : `status.${k}`)} <span className="text-ink-3 tabular-nums">{n}</span></button>;
        })}
      </div>
      {shown.length === 0 ? <EmptyState title={t('inbox.noneHere')} /> : (
        <div className="card overflow-hidden">
          <table className="grid-table">
            <thead><tr><th>{t('inbox.h.rank')}</th><th>{t('inbox.h.finding')}</th><th className="max-xl:hidden">{t('inbox.strongest')}</th><th className="max-sm:hidden">{t('inbox.h.score')}</th><th className="max-md:hidden">{t('inbox.h.status')}</th><th className="w-14"><span className="sr-only">{t('sites.open')}</span></th></tr></thead>
            <tbody ref={body}>
              {shown.map((r, i) => {
                const link = r.kind === 'cluster' ? `/discover/${r.ref_id}` : `/obs/${r.ref_id}`, on = open === r.id;
                return (
                  <Fragment key={r.id}>
                    <tr data-flip={r.id} data-story={i === 0 ? 'inbox-rank-1' : undefined} onClick={() => { setActive(i); setOpen(on ? null : r.id); }}
                      className={`rise cursor-pointer ${i === active || on ? 'bg-surface-2' : ''}`} style={{ ['--i' as string]: Math.min(i, 12) }}>
                      <td className="w-16 text-xl font-semibold tracking-[-0.03em] tabular-nums">{r.rank}</td>
                      <td>
                        <span className="flex items-center gap-4">
                          {r.thumb_url ? <img src={r.thumb_url} alt="" loading="lazy" className="h-14 w-24 shrink-0 rounded-[10px] bg-media object-cover max-sm:w-16" /> : <span className="h-14 w-24 shrink-0 rounded-[10px] bg-surface-3 max-sm:w-16" />}
                          <span className="min-w-0"><span className="block font-medium">{r.title}</span><span className="block text-[13px] text-ink-2">{where(r)}</span>
                            {r.note && <span className="mt-1 flex items-center gap-1.5 text-[13px] text-ink-2"><StickyNote size={13} aria-hidden />{r.note}</span>}</span>
                        </span>
                      </td>
                      <td className="max-xl:hidden"><span className="flex gap-1.5">{top(r).map((k) => <span key={k} className="chip">{t(`priority.${k}`)}</span>)}</span></td>
                      <td className="max-sm:hidden"><span className="flex items-center gap-3"><b className="w-7 text-lg font-semibold tabular-nums">{Math.round(r.priority.score)}</b><ScoreBreakdown priority={r.priority} /></span></td>
                      <td className="max-md:hidden" onClick={(e) => e.stopPropagation()}><Status r={r} patch={patch} /></td>
                      <td><ChevronDown size={18} aria-hidden className={`text-ink-3 transition-transform duration-200 ${on ? 'rotate-180' : ''}`} /></td>
                    </tr>
                    {on && (
                      <tr className="!bg-surface-2">
                        <td className="!border-t-0" />
                        <td colSpan={5} className="!border-t-0 !pt-1 !pb-6">
                          <div className="rise grid max-w-4xl gap-x-12 gap-y-6 md:grid-cols-2">
                            <div><p className="mb-3 font-medium">{t('inbox.why')}</p><ScoreBreakdown priority={r.priority} labels /></div>
                            <div className="flex flex-col items-start gap-4">
                              <p className="text-ink-2">{r.why}.</p>
                              <label className="grid w-full gap-1.5"><span className="tag">{t('inbox.note')}</span>
                                <input id="note" className="field w-full" defaultValue={r.note}
                                  onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} onBlur={(e) => e.target.value !== (r.note ?? '') && patch(r.id, { note: e.target.value })} /></label>
                              <div className="flex flex-wrap items-center gap-3"><Link className="btn btn-primary group" to={link} viewTransition>{t('discover.open')}<ArrowRight size={16} aria-hidden className="transition-transform duration-200 group-hover:translate-x-0.5" /></Link><span className="md:hidden"><Status r={r} patch={patch} /></span></div>
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-4 text-[13px] text-ink-3 max-md:hidden">{t('inbox.keys')}</p>
    </div>
  );
}

function Status({ r, patch }: { r: InboxItem; patch: (id: string, body: { status: InboxStatus }) => void }) {
  const { t } = useTranslation();
  return (
    <select className="field w-44" value={r.status} onChange={(e) => patch(r.id, { status: e.target.value as InboxStatus })} aria-label={t('inbox.h.status')}>
      {STATUSES.map((s) => <option key={s} value={s}>{t(`status.${s}`)}</option>)}
    </select>
  );
}
