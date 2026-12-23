import { useInfiniteQuery } from '@tanstack/react-query';
import { useVirtualizer } from '@tanstack/react-virtual';
import { LayoutGrid, List, Play, TriangleAlert, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate, useSearchParams } from 'react-router';
import { BucketBadge, Confidence, ModalityIcon, PriorityPill } from '@/components/evidence/badges';
import { PageTitle } from '@/components/ui/layout';
import { EmptyState, PanelError, Skeleton } from '@/components/ui/states';
import { api } from '@/lib/api';
import { BUCKETS } from '@/lib/buckets';
import { count, date, siteName, time } from '@/lib/format';
import { usePlayer } from '@/lib/player';
import { useApi } from '@/lib/hooks';
import type { ObservationSummary, Overview, Page } from '@/lib/types';

const DATE_PRESETS = [1, 3, 7];
const daysAgo = (n: number) => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(Date.now() - n * 86_400_000);

export function Headline({ s }: { s: ObservationSummary }) {
  const { t } = useTranslation();
  if (s.bucket === 'known' && s.headline_species) return <><span className="font-medium">{s.headline_species.common}</span> <i className="text-ink-2">{s.headline_species.scientific}</i></>;
  return <span className="font-medium">{t(`headline.${s.bucket}`)}</span>;
}

export default function Feed() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const sites = useApi<Overview>('/overview');
  const [params, setParams] = useSearchParams();
  const grid = params.get('view') === 'grid';
  const query = new URLSearchParams(params);
  query.delete('view'); query.delete('story'); query.delete('lang');
  const qs = query.toString();

  const q = useInfiniteQuery({
    queryKey: ['feed', qs], initialPageParam: '',
    queryFn: ({ pageParam }) => api.get<Page<ObservationSummary>>(`/observations?${qs}${pageParam && `&cursor=${pageParam}`}&limit=100`),
    getNextPageParam: (p) => p.next_cursor ?? undefined,
  });
  const rows = q.data?.pages.flatMap((p) => p.items) ?? [];
  const total = q.data?.pages[0]?.total ?? 0;

  const set = (k: string, v: string | null) => setParams((p) => { if (v) p.set(k, v); else p.delete(k); return p; }, { replace: true });
  const toggleBucket = (b: string) => setParams((p) => {
    const now = p.getAll('bucket');
    p.delete('bucket');
    (now.includes(b) ? now.filter((x) => x !== b) : [...now, b]).forEach((x) => p.append('bucket', x));
    return p;
  }, { replace: true });

  return (
    <div>
      <PageTitle tag={t('feed.tag')} title={t('nav.feed')} sub={t('feed.sub')}>
        <div className="flex items-center gap-2">
          <span className="font-mono text-sm">{t('feed.total', { n: count(total) })}</span>
          <button className={`btn ${grid ? '' : 'btn-on'}`} onClick={() => set('view', null)} aria-label={t('feed.list')}><List size={15} /></button>
          <button className={`btn ${grid ? 'btn-on' : ''}`} onClick={() => set('view', 'grid')} aria-label={t('feed.grid')}><LayoutGrid size={15} /></button>
        </div>
      </PageTitle>

      <div className="mb-3 flex flex-wrap items-center gap-2">
        {BUCKETS.map((b) => (
          <button key={b} onClick={() => toggleBucket(b)} aria-pressed={params.getAll('bucket').includes(b)}
            className={`rounded-full p-0.5 transition-opacity ${params.has('bucket') && !params.getAll('bucket').includes(b) ? 'opacity-40' : ''}`}><BucketBadge bucket={b} /></button>
        ))}
        <select className="field" value={params.get('modality') ?? ''} onChange={(e) => set('modality', e.target.value)} aria-label={t('feed.modality')}>
          <option value="">{t('feed.anyModality')}</option><option value="audio">{t('modality.audio')}</option><option value="image">{t('modality.image')}</option>
        </select>
        <select className="field" value={params.get('site') ?? ''} onChange={(e) => set('site', e.target.value)} aria-label={t('feed.site')}>
          <option value="">{t('feed.anySite')}</option>{sites.data?.sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
        <select className="field" value={params.get('from') ?? ''} onChange={(e) => set('from', e.target.value)} aria-label={t('feed.date')}>
          <option value="">{t('feed.anyDate')}</option>{DATE_PRESETS.map((n) => <option key={n} value={daysAgo(n)}>{t('feed.lastDays', { n })}</option>)}
        </select>
        <select className="field" value={params.get('conf_min') ?? ''} onChange={(e) => set('conf_min', e.target.value)} aria-label={t('feed.conf')}>
          <option value="">{t('feed.anyConf')}</option><option value="0.5">≥ 50%</option><option value="0.8">≥ 80%</option>
        </select>
        <select className="field" value={params.get('missing') ?? ''} onChange={(e) => set('missing', e.target.value)} aria-label={t('feed.missing')}>
          <option value="">{t('feed.missing')}</option><option value="audio">{t('modality.audio')}</option><option value="image">{t('modality.image')}</option>
        </select>
        <label className="field flex items-center gap-1.5"><input type="checkbox" checked={params.get('conflict') === 'true'} onChange={(e) => set('conflict', e.target.checked ? 'true' : null)} />{t('feed.conflict')}</label>
        <select className="field" value={params.get('sort') ?? 'time'} onChange={(e) => set('sort', e.target.value)} aria-label={t('feed.sort')}>
          <option value="time">{t('feed.byTime')}</option><option value="priority">{t('feed.byPriority')}</option><option value="confidence">{t('feed.byConf')}</option>
        </select>
        {params.get('q') && <button className="btn" onClick={() => set('q', null)}>“{params.get('q')}” <X size={12} /></button>}
      </div>

      {q.error ? <PanelError message={q.error.message} onRetry={() => void q.refetch()} />
        : q.isPending ? <div className="space-y-2">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-14" />)}</div>
        : rows.length === 0 ? <EmptyState title={t('feed.empty')} hint={t('feed.emptyHint')} />
        : <Rows key={qs + grid} rows={rows} grid={grid} more={() => { if (q.hasNextPage && !q.isFetchingNextPage) void q.fetchNextPage(); }}
            open={(id) => void nav(`/obs/${id}`, { viewTransition: true })} />}
    </div>
  );
}

function Rows({ rows, grid, more, open }: { rows: ObservationSummary[]; grid: boolean; more: () => void; open: (id: string) => void }) {
  const { t } = useTranslation();
  const box = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState(0);
  const toggle = usePlayer((s) => s.toggle);
  const cols = grid ? 5 : 1;
  const virt = useVirtualizer({ count: Math.ceil(rows.length / cols), getScrollElement: () => box.current, estimateSize: () => (grid ? 210 : 68), overscan: 6 });
  const items = virt.getVirtualItems();
  const lastIndex = items.at(-1)?.index ?? 0;
  useEffect(() => { if (lastIndex >= Math.ceil(rows.length / cols) - 4) more(); }, [lastIndex, rows.length, cols, more]);

  const play = (s: ObservationSummary) => s.mini_spec_url && void toggle(s.mini_spec_url.replace('/spec/', '/audio/').replace('.webp', '.wav'), s.id);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).matches('input,textarea,select,button,a')) return;
      const move = e.key === 'j' ? 1 : e.key === 'k' ? -1 : 0;
      if (move) setActive((a) => { const n = Math.min(rows.length - 1, Math.max(0, a + move)); virt.scrollToIndex(Math.floor(n / cols)); return n; });
      else if (e.key === 'Enter' && rows[active]) open(rows[active].id);
      else if (e.key === ' ' && rows[active]) { e.preventDefault(); play(rows[active]); }
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  });

  return (
    <div ref={box} className="card h-[calc(100vh-17rem)] min-h-96 overflow-auto">
      <div className="relative" style={{ height: virt.getTotalSize() }}>
        {items.map((v) => (
          <div key={v.key} className="absolute inset-x-0 grid" style={{ transform: `translateY(${v.start}px)`, height: v.size, gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
            {rows.slice(v.index * cols, v.index * cols + cols).map((s, ci) => {
              const i = v.index * cols + ci;
              const media = s.thumb_url ?? s.mini_spec_url;
              const thumb = (cls: string) => (
                <span className={`sweep-host relative block shrink-0 overflow-hidden rounded-control bg-media ${cls}`} style={{ viewTransitionName: i === active ? 'hero-media' : undefined }}>
                  {media && <img src={media} alt="" loading="lazy" className="size-full object-cover" />}<span className="sweep" />
                </span>
              );
              const sel = i === active ? 'bg-plane ring-2 ring-inset ring-brand-700' : 'hover:bg-plane';
              return grid ? (
                <button key={s.id} className={`m-1.5 flex flex-col gap-1.5 rounded-control border border-hairline p-2 text-left ${sel}`} onClick={() => open(s.id)} onFocus={() => setActive(i)}>
                  {thumb('h-28 w-full')}<BucketBadge bucket={s.bucket} size="sm" /><span className="truncate text-xs"><Headline s={s} /></span>
                </button>
              ) : (
                <div key={s.id} data-story={i === 0 ? 'feed-first-row' : undefined} className={`flex cursor-pointer items-center gap-3 border-b border-hairline px-3 ${sel}`}
                  onClick={() => open(s.id)} onMouseEnter={() => setActive(i)}>
                  {thumb('h-12 w-28')}
                  <span className="w-40 shrink-0"><BucketBadge bucket={s.bucket} size="sm" /></span>
                  <button className="min-w-0 flex-1 text-left" onClick={(e) => { e.stopPropagation(); open(s.id); }}>
                    <span className="block truncate"><Headline s={s} /></span>
                    <span className="block font-mono text-[11px] text-ink-2">{s.id} · {siteName(s.site_id)} · {date(s.recorded_at)} {time(s.recorded_at)}</span>
                  </button>
                  <span className="hidden w-28 text-xs lg:block">{s.p !== undefined && <Confidence p={s.p} band={s.band} />}</span>
                  <span className="flex w-14">{(['audio', 'image'] as const).map((m) => <ModalityIcon key={m} modality={m} present={!!s.modalities[m]?.present} weight={s.modalities[m]?.weight} />)}</span>
                  <span className="w-5">{s.conflict >= 0.4 && <TriangleAlert size={15} className="text-ink-1" aria-label={t('feed.conflict')} />}</span>
                  <PriorityPill score={s.priority} />
                  <button className="btn !p-1.5" disabled={!s.mini_spec_url} aria-label={t('player.play')} onClick={(e) => { e.stopPropagation(); play(s); }}><Play size={13} /></button>
                </div>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}
