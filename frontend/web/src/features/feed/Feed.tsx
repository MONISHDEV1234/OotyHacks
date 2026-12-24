import { useInfiniteQuery } from '@tanstack/react-query';
import { useWindowVirtualizer } from '@tanstack/react-virtual';
import { LayoutGrid, List, Pause, Play, SlidersHorizontal, TriangleAlert, X } from 'lucide-react';
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { BucketBadge, Confidence, ModalityIcon, PriorityMeter } from '@/components/evidence/badges';
import { PageTitle } from '@/components/ui/layout';
import { Popover } from '@/components/ui/Popover';
import { EmptyState, PanelError, Skeleton } from '@/components/ui/states';
import { api } from '@/lib/api';
import { BUCKET, BUCKETS } from '@/lib/buckets';
import { clipUrl, count, date, pct, siteName, time } from '@/lib/format';
import { usePlayer } from '@/lib/player';
import { useApi, useScrolled } from '@/lib/hooks';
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
  const names = useMemo(() => new Map(sites.data?.sites.map((s) => [s.id, s.name])), [sites.data]);
  const stuck = useScrolled(150);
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

  // every filter in use, named, so it can be seen and taken off again
  const v = (k: string) => params.get(k) ?? '';
  const used = ([
    ['q', `“${v('q')}”`], ['site', names.get(v('site')) ?? siteName(v('site'))], ['from', t('feed.since', { d: v('from') && date(`${v('from')}T12:00:00+05:30`) })],
    ['modality', t(`modality.${v('modality')}`)], ['missing', t('modality.absent', { m: t(`modality.${v('missing')}`) })], ['conf_min', `≥ ${pct(Number(v('conf_min')))}`], ['conflict', t('feed.conflict')],
  ] as const).filter(([k]) => params.get(k));
  const clear = () => setParams((p) => { for (const k of ['bucket', ...used.map(([k]) => k)]) p.delete(k); return p; }, { replace: true });
  const picked = params.getAll('bucket');

  return (
    <div>
      <PageTitle title={t('nav.feed')} sub={t('feed.sub')}>
        <p className="text-ink-2"><span className="mr-2 text-[2rem] font-semibold leading-none tracking-[-0.045em] text-ink-1">{count(total)}</span>{t('sites.observations').toLowerCase()}</p>
      </PageTitle>

      <div className="sticky top-16 z-20 -mt-3 pb-3 pt-3">
        <div aria-hidden className={`absolute inset-y-0 -left-[50vw] -right-[50vw] -z-10 border-b transition-[background-color,border-color] duration-300 ${stuck ? 'glass border-hairline' : 'border-transparent'}`} />
        <div className="flex flex-wrap items-center gap-2">
          <div className="chips !gap-1.5 max-sm:w-[calc(100%+2.5rem)] sm:mr-auto" role="group" aria-label={t('eco.bucket')}>
            {BUCKETS.map((b) => {
              const on = picked.includes(b), Icon = BUCKET[b].icon, c = `var(--color-bucket-${b})`;
              return (
                <button key={b} onClick={() => toggleBucket(b)} aria-pressed={on} className={`btn !rounded-full !px-3.5 ${picked.length && !on ? 'text-ink-3' : ''}`}
                  style={on ? { borderColor: c, background: `color-mix(in oklab, ${c} 24%, var(--color-surface-1))` } : undefined}>
                  <Icon size={15} style={{ color: c }} aria-hidden />{t(BUCKET[b].labelKey)}
                </button>
              );
            })}
          </div>
          <Popover className="btn" button={<><SlidersHorizontal size={15} aria-hidden />{t('feed.more')}</>}>
            <div className="grid gap-4">
              {([
                ['site', 'feed.site', [['', t('feed.anySite')], ...(sites.data?.sites.map((s) => [s.id, s.name]) ?? [])]],
                ['from', 'feed.date', [['', t('feed.anyDate')], ...DATE_PRESETS.map((n) => [daysAgo(n), t('feed.lastDays', { n })])]],
                ['modality', 'feed.modality', [['', t('feed.anyModality')], ['audio', t('modality.audio')], ['image', t('modality.image')]]],
                ['missing', 'feed.missing', [['', t('feed.anything')], ['audio', t('modality.audio')], ['image', t('modality.image')]]],
                ['conf_min', 'feed.conf', [['', t('feed.anyConf')], ['0.5', '≥ 50%'], ['0.8', '≥ 80%']]],
              ] as [string, string, string[][]][]).map(([k, label, options]) => (
                <label key={k} className="grid gap-1.5"><span className="tag">{t(label)}</span>
                  <select className="field" value={v(k)} onChange={(e) => set(k, e.target.value)}>{options.map(([value, name]) => <option key={value} value={value}>{name}</option>)}</select></label>
              ))}
              <label className="flex cursor-pointer items-center gap-2.5"><input type="checkbox" className="size-4" checked={v('conflict') === 'true'} onChange={(e) => set('conflict', e.target.checked ? 'true' : null)} />{t('feed.conflict')}</label>
            </div>
          </Popover>
          <select className="field" value={params.get('sort') ?? 'time'} onChange={(e) => set('sort', e.target.value)} aria-label={t('feed.sort')}>
            <option value="time">{t('feed.byTime')}</option><option value="priority">{t('feed.byPriority')}</option><option value="confidence">{t('feed.byConf')}</option>
          </select>
          <div className="seg max-sm:ml-auto" role="group">
            <button aria-pressed={!grid} onClick={() => set('view', null)} aria-label={t('feed.list')} title={t('feed.list')} className="!px-2.5"><List size={16} aria-hidden /></button>
            <button aria-pressed={grid} onClick={() => set('view', 'grid')} aria-label={t('feed.grid')} title={t('feed.grid')} className="!px-2.5"><LayoutGrid size={16} aria-hidden /></button>
          </div>
        </div>
        {(used.length > 0 || picked.length > 0) && (
          <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
            {used.map(([k, name]) => <button key={k} className="btn btn-on btn-sm" onClick={() => set(k, null)} aria-label={t('feed.takeOff', { name })}>{name}<X size={13} aria-hidden /></button>)}
            <button className="btn btn-quiet btn-sm" onClick={clear}>{t('feed.clear')}</button>
          </div>
        )}
      </div>

      {q.error ? <PanelError message={q.error.message} onRetry={() => void q.refetch()} />
        : q.isPending ? <div className="space-y-3 pt-2">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-16" />)}</div>
        : rows.length === 0 ? <EmptyState title={t('feed.empty')} hint={t('feed.emptyHint')} />
        : <Rows key={qs + grid} rows={rows} grid={grid} siteNames={names} more={() => { if (q.hasNextPage && !q.isFetchingNextPage) void q.fetchNextPage(); }}
            open={(id) => void nav(`/obs/${id}`, { viewTransition: true })} />}
    </div>
  );
}

/** The list scrolls with the page, so coming back from an observation lands where you left. Only the rows near the screen exist. */
function Rows({ rows, grid, siteNames, more, open }: { rows: ObservationSummary[]; grid: boolean; siteNames: Map<string, string>; more: () => void; open: (id: string) => void }) {
  const { t } = useTranslation();
  const box = useRef<HTMLDivElement>(null);
  const [{ top, width }, setPlace] = useState({ top: 0, width: 1280 });
  const [active, setActive] = useState(0);
  const toggle = usePlayer((s) => s.toggle), playing = usePlayer((s) => (s.playing ? s.url : null));
  useLayoutEffect(() => {
    const measure = () => { const r = box.current!.getBoundingClientRect(); setPlace({ top: r.top + window.scrollY, width: r.width }); };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(box.current!);
    return () => ro.disconnect();
  }, []);
  const cols = !grid ? 1 : width > 1180 ? 4 : width > 860 ? 3 : width > 520 ? 2 : 1;
  const virt = useWindowVirtualizer({ count: Math.ceil(rows.length / cols), estimateSize: () => (grid ? Math.round((width / cols) * 0.62) + 96 : 78), overscan: 8, scrollMargin: top, scrollPaddingStart: 170, scrollPaddingEnd: 40 });
  useEffect(() => virt.measure(), [cols, width, grid]); // eslint-disable-line react-hooks/exhaustive-deps
  const items = virt.getVirtualItems();
  const lastIndex = items.at(-1)?.index ?? 0;
  useEffect(() => { if (lastIndex >= Math.ceil(rows.length / cols) - 4) more(); }, [lastIndex, rows.length, cols, more]);

  const clip = (s: ObservationSummary) => (s.mini_spec_url ? clipUrl(s.mini_spec_url) : null);
  const play = (s: ObservationSummary) => { const url = clip(s); if (url) void toggle(url, s.id); };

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

  const media = (s: ObservationSummary, i: number, cls: string) => (
    <span className={`relative block shrink-0 overflow-hidden bg-media ${cls}`} style={{ viewTransitionName: i === active ? 'hero-media' : undefined }}>
      {(s.thumb_url ?? s.mini_spec_url) && <img src={s.thumb_url ?? s.mini_spec_url} alt="" loading="lazy" className="size-full object-cover transition-transform duration-500 ease-out-soft group-hover:scale-105" />}
    </span>
  );
  const where = (s: ObservationSummary) => `${siteNames.get(s.site_id) ?? siteName(s.site_id)} · ${date(s.recorded_at)}, ${time(s.recorded_at)}`;
  const PlayButton = ({ s }: { s: ObservationSummary }) => {
    const on = !!playing && playing === clip(s);
    return <button className={`btn btn-icon relative z-10 !rounded-full ${on ? 'btn-primary' : ''}`} aria-label={t(on ? 'player.pause' : 'player.play')} onClick={(e) => { e.stopPropagation(); play(s); }}>{on ? <Pause size={15} /> : <Play size={15} />}</button>;
  };

  return (
    <div>
      {!grid && (
        <div aria-hidden className="hidden items-center gap-5 px-4 pb-2.5 text-[13px] text-ink-3 lg:flex">
          <span className="w-28 shrink-0" /><span className="w-48 shrink-0">{t('eco.bucket')}</span><span className="flex-1">{t('feed.col.what')}</span>
          <span className="w-32">{t('feed.col.sure')}</span><span className="w-16">{t('inbox.h.evidence')}</span><span className="w-28">{t('feed.byPriority')}</span><span className="w-9" />
        </div>
      )}
      <div ref={box} className={grid ? '' : 'card overflow-hidden'}>
        <div className="relative" style={{ height: virt.getTotalSize() }}>
          {items.map((v) => (
            <div key={v.key} className={`absolute inset-x-0 top-0 grid ${grid ? 'gap-x-4 pb-4' : ''}`} style={{ transform: `translateY(${v.start - virt.options.scrollMargin}px)`, height: v.size, gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
              {rows.slice(v.index * cols, v.index * cols + cols).map((s, ci) => {
                const i = v.index * cols + ci, on = i === active;
                if (grid) return (
                  <article key={s.id} className={`card card-live group relative flex min-h-0 flex-col overflow-hidden ${on ? '!border-brand-700/50' : ''}`} onMouseEnter={() => setActive(i)}>
                    {media(s, i, 'min-h-0 flex-1')}
                    <span className="absolute left-3 top-3"><BucketBadge bucket={s.bucket} size="sm" /></span>
                    <div className="flex items-center gap-3 p-4">
                      <div className="min-w-0 flex-1">
                        <Link to={`/obs/${s.id}`} viewTransition className="cover-link block truncate" onFocus={() => setActive(i)}><Headline s={s} /></Link>
                        <p className="truncate text-[13px] text-ink-2">{where(s)}</p>
                      </div>
                      {clip(s) && <PlayButton s={s} />}
                    </div>
                  </article>
                );
                return (
                  <div key={s.id} data-story={i === 0 ? 'feed-first-row' : undefined} onClick={() => open(s.id)} onMouseEnter={() => setActive(i)}
                    className={`group relative flex cursor-pointer items-center gap-3 px-3 transition-colors duration-150 sm:gap-5 sm:px-4 ${i ? 'border-t border-hairline' : ''} ${on ? 'bg-surface-2' : ''}`}>
                    <span aria-hidden className={`absolute inset-y-3 left-0 w-[3px] rounded-r-full bg-brand-700 transition-opacity duration-150 ${on ? '' : 'opacity-0'}`} />
                    {media(s, i, 'h-[3.375rem] w-20 rounded-[10px] sm:w-28')}
                    <span className="hidden w-48 shrink-0 md:block"><BucketBadge bucket={s.bucket} size="sm" /></span>
                    <span className="min-w-0 flex-1">
                      <Link to={`/obs/${s.id}`} viewTransition onClick={(e) => e.stopPropagation()} onFocus={() => setActive(i)} className="flex min-w-0 items-center gap-2"><span aria-hidden className="size-2 shrink-0 rounded-full md:hidden" style={{ background: BUCKET[s.bucket].light }} /><span className="truncate"><Headline s={s} /></span></Link>
                      <span className="block truncate text-[13px] text-ink-2">{where(s)}</span>
                    </span>
                    <span className="hidden w-32 text-sm lg:block">{s.p !== undefined && <Confidence p={s.p} band={s.band} />}</span>
                    <span className="hidden w-16 items-center gap-1 lg:flex">{(['audio', 'image'] as const).map((m) => <ModalityIcon key={m} modality={m} present={!!s.modalities[m]?.present} weight={s.modalities[m]?.weight} />)}
                      {s.conflict >= 0.4 && <TriangleAlert size={15} className="shrink-0 text-status-warning" aria-label={t('feed.conflict')} />}</span>
                    <span className="hidden w-28 lg:block">{s.priority !== undefined && <PriorityMeter score={s.priority} />}</span>
                    <span className="w-9">{clip(s) && <PlayButton s={s} />}</span>
                  </div>
                );
              })}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
