import { useQueryClient } from '@tanstack/react-query';
import { ArrowDownWideNarrow, Download } from 'lucide-react';
import { Fragment, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { PRIORITY_PARTS, ScoreBreakdown } from '@/components/evidence/badges';
import { PageTitle } from '@/components/ui/layout';
import { EmptyState, Query } from '@/components/ui/states';
import { api } from '@/lib/api';
import { useApi, useFlip } from '@/lib/hooks';
import type { InboxItem, InboxStatus } from '@/lib/types';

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
    <Query q={q}>{(rows) => (rows.length ? <Table rows={rows} /> : <EmptyState title={t('inbox.empty')} />)}</Query>
  );
}

function Table({ rows }: { rows: InboxItem[] }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState<string | null>(null);
  const [byScore, setByScore] = useState(false);
  const [error, setError] = useState('');
  const shown = byScore ? [...rows].sort((a, b) => b.priority.score - a.priority.score) : rows;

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

  return (
    <div>
      <PageTitle tag={t('inbox.tag')} title={t('nav.inbox')} sub={t('inbox.sub')}>
        <div className="flex gap-2">
          <button className={`btn ${byScore ? 'btn-on' : ''}`} onClick={() => setByScore((v) => !v)}><ArrowDownWideNarrow size={14} />{t('inbox.rerank')}</button>
          <button className="btn" onClick={() => csv(shown)}><Download size={14} />CSV</button>
        </div>
      </PageTitle>
      {error && <p role="alert" className="mb-2 text-status-critical">{error}</p>}
      <div className="card overflow-x-auto">
        <table className="w-full text-left">
          <thead><tr className="tag border-b border-axis">{['rank', 'evidence', 'finding', 'score', 'status'].map((h) => <th key={h} className="px-3 py-2 font-normal">{t(`inbox.h.${h}`)}</th>)}</tr></thead>
          <tbody ref={body}>
            {shown.map((r, i) => (
              <Fragment key={r.id}>
                <tr data-flip={r.id} data-story={i === 0 ? 'inbox-rank-1' : undefined} onClick={() => { setActive(i); setOpen(open === r.id ? null : r.id); }}
                  className={`rise cursor-pointer border-b border-hairline ${i === active ? 'bg-plane ring-2 ring-inset ring-brand-700' : 'hover:bg-plane'}`} style={{ ['--i' as string]: Math.min(i, 12) }}>
                  <td className="px-3 py-2 font-mono text-2xl font-semibold text-axis">{String(r.rank).padStart(2, '0')}</td>
                  <td className="px-3 py-2">{r.thumb_url ? <img src={r.thumb_url} alt="" loading="lazy" className="h-10 w-24 rounded-control bg-media object-cover" /> : <span className="block h-10 w-24 rounded-control bg-hairline" />}</td>
                  <td className="px-3 py-2"><span className="block font-medium">{r.title}</span><span className="block text-xs text-ink-2">{t(`inbox.kind.${r.kind}`)} · {r.why.startsWith(r.title) ? <span className="font-mono">{r.ref_id}</span> : r.why}</span></td>
                  <td className="px-3 py-2"><span className="flex items-end gap-2"><ScoreBreakdown priority={r.priority} /><b className="font-mono text-lg">{Math.round(r.priority.score)}</b></span></td>
                  <td className="px-3 py-2" onClick={(e) => e.stopPropagation()}>
                    <select className="field" value={r.status} onChange={(e) => patch(r.id, { status: e.target.value as InboxStatus })} aria-label={t('inbox.h.status')}>
                      {STATUSES.map((s) => <option key={s} value={s}>{t(`status.${s}`)}</option>)}
                    </select>
                    {r.note && <p className="max-w-40 truncate text-xs text-ink-2">{r.note}</p>}
                  </td>
                </tr>
                {open === r.id && (
                  <tr className="border-b border-axis bg-plane">
                    <td />
                    <td colSpan={4} className="px-3 py-3">
                      <div className="rise grid max-w-3xl gap-4 md:grid-cols-2">
                        <div><p className="tag mb-2">{t('inbox.why')}</p><ScoreBreakdown priority={r.priority} labels /></div>
                        <div className="space-y-2">
                          <p>{r.why}</p>
                          <input id="note" className="field w-full" placeholder={t('inbox.note')} defaultValue={r.note} aria-label={t('inbox.note')}
                            onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} onBlur={(e) => e.target.value !== (r.note ?? '') && patch(r.id, { note: e.target.value })} />
                          <Link className="btn" to={r.kind === 'cluster' ? `/discover/${r.ref_id}` : `/obs/${r.ref_id}`} viewTransition>{t('discover.open')} →</Link>
                        </div>
                      </div>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
      <p className="tag mt-2">{t('inbox.keys')}</p>
    </div>
  );
}
