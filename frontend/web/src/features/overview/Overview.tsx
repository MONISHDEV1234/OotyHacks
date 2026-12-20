import { useQuery } from '@tanstack/react-query';
import { ArrowRight, Pause, Play } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { PriorityPill } from '@/components/evidence/badges';
import { axis, Chart } from '@/components/ui/Chart';
import { Card } from '@/components/ui/layout';
import { Query, Skeleton } from '@/components/ui/states';
import { api } from '@/lib/api';
import { BUCKET, INK, SEQ } from '@/lib/buckets';
import { count, metres } from '@/lib/format';
import { useApi, useCountUp } from '@/lib/hooks';
import type { ObservationSummary, Overview as Data, Page, Trends } from '@/lib/types';
import { Field } from './Field';
import { AnimalStage, StageCaption } from '@/components/stage/AnimalStage';
import { usePlayer } from '@/lib/player';
import { planOf, subjectFor } from '@/three/bodyplan';
import type { Observation } from '@/lib/types';

/** Every observation summary, page by page. */
function useAll() {
  return useQuery({
    queryKey: ['all-observations'],
    queryFn: async () => {
      const out: ObservationSummary[] = [];
      for (let cursor: string | null = '0'; cursor !== null;) {
        const page: Page<ObservationSummary> = await api.get(`/observations?limit=200&cursor=${cursor}`);
        out.push(...page.items);
        cursor = page.next_cursor;
      }
      return out;
    },
  });
}

function Stat({ label, value, i }: { label: string; value: number; i: number }) {
  const shown = useCountUp(value, 1400);
  return (
    <div className="rise px-6 py-5 first:pl-0" style={{ ['--i' as string]: i + 6 }}>
      <p className="text-[2rem] font-semibold leading-none tracking-[-0.04em] tabular-nums">{count(Math.round(shown))}</p>
      <p className="mt-2 text-ink-2">{label}</p>
    </div>
  );
}

export default function Overview() {
  const q = useApi<Data>('/overview');
  const all = useAll();
  const fallback = <div className="space-y-6 pt-10"><Skeleton className="h-28 max-w-3xl" /><Skeleton className="h-96" /></div>;
  if (all.error) return <Query q={all}>{() => null}</Query>;
  return <Query q={q} fallback={fallback}>{(d) => (all.data ? <Board d={d} rows={all.data} /> : fallback)}</Query>;
}

function Board({ d, rows }: { d: Data; rows: ObservationSummary[] }) {
  const { t, i18n } = useTranslation();
  const trends = useApi<Trends>('/trends');
  const unfamiliar = rows.filter((r) => r.bucket === 'unfamiliar').length;
  const top = d.top_priorities[0]?.priority.score ?? 0;
  const maxCount = Math.max(...d.sites.map((s) => s.count), 1);
  const sites = [...d.sites].sort((a, b) => b.elevation_m - a.elevation_m);

  return (
    <div className="space-y-6">
      <section className="-mx-5 grid min-h-[calc(100vh-4rem)] items-center gap-6 px-5 pb-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <div>
          <h1 className="rise max-w-3xl text-[clamp(2.4rem,4.4vw,4.1rem)] font-semibold leading-[1.03] tracking-[-0.045em]">
            {t('overview.h1', { n: count(rows.length) })}{' '}
            <span className="text-ink-2">{t('overview.h2', { u: count(unfamiliar) })}</span>
          </h1>
          <p className="rise mt-6 flex flex-wrap gap-1.5" style={{ ['--i' as string]: 2 }}>
            <span className="chip">{t('overview.chipAudio')}</span><span className="chip">{t('overview.chipImage')}</span><span className="chip">{t('overview.chipOpen')}</span>
            <span className="chip">{t('overview.chipSites', { n: d.sites.length })}</span><span className="chip">{t('overview.chipNights', { n: new Set(rows.map((r) => r.recorded_at.slice(0, 10))).size })}</span>
          </p>
          <div className="rise mt-6 flex flex-wrap gap-3" style={{ ['--i' as string]: 3 }}>
            <Link to="/feed?bucket=unfamiliar" viewTransition className="btn btn-primary group !px-4 !py-2">
              {t('overview.cta')} <ArrowRight size={15} className="transition-transform duration-200 group-hover:translate-x-0.5" />
            </Link>
            <Link to="/?story=1" className="btn !px-4 !py-2"><Play size={13} />{t('overview.demo')}</Link>
          </div>
        </div>
        <Featured rows={rows} />
      </section>

      <Card i={4} title={t('field.title')}><Field rows={rows} sites={d.sites} /></Card>

      <div className="flex flex-wrap divide-x divide-hairline" data-story="kpi-row">
        <Stat i={0} label={t('kpi.processed')} value={d.processed} />
        <Stat i={1} label={t('kpi.unfamiliarObs')} value={unfamiliar} />
        <Stat i={2} label={t('kpi.clusters')} value={d.new_clusters} />
        <Stat i={3} label={t('kpi.priority')} value={top} />
        <Stat i={4} label={t('kpi.health')} value={d.data_health_score} />
      </div>

      <div className="grid gap-6 xl:grid-cols-12">
        <Card i={2} className="xl:col-span-7" title={t('overview.top')}>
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
        <Card i={3} className="xl:col-span-5" title={t('overview.sites')}>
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
          <p className="tag mt-3">{t('overview.sitesNote')}</p>
        </Card>
      </div>

      <Query q={trends}>{(tr) => <TrendStrip tr={tr} lang={i18n.language} />}</Query>
    </div>
  );
}

function TrendStrip({ tr, lang }: { tr: Trends; lang: string }) {
  const { t } = useTranslation();
  const [heat, hours] = useMemo(() => {
    const bands = [...new Set(tr.richness_by_elev_month.map((x) => x.elev_band))];
    const months = Array.from({ length: 12 }, (_, i) => new Intl.DateTimeFormat(lang, { month: 'short' }).format(new Date(2026, i, 1)));
    const values = tr.richness_by_elev_month.map((x) => x.species);
    return [
      {
        grid: { left: 80, right: 8, top: 8, bottom: 64 }, tooltip: {},
        xAxis: axis({ type: 'category', data: months }), yAxis: axis({ type: 'category', data: bands, name: 'm' }),
        visualMap: { min: Math.min(...values), max: Math.max(...values), orient: 'horizontal', left: 'center', bottom: 0, inRange: { color: SEQ }, textStyle: { color: INK.ink2 }, itemHeight: 90, itemWidth: 10, text: [String(Math.max(...values)), String(Math.min(...values))] },
        series: [{ type: 'heatmap', data: tr.richness_by_elev_month.map((x) => [x.month - 1, bands.indexOf(x.elev_band), x.species]), itemStyle: { borderColor: INK.surface, borderWidth: 2 } }],
      },
      {
        grid: { left: 36, right: 12, top: 30, bottom: 26 }, tooltip: { trigger: 'axis' }, legend: { top: 0, textStyle: { color: INK.ink2 } },
        xAxis: axis({ type: 'category', data: Array.from({ length: 24 }, (_, h) => h), boundaryGap: false }), yAxis: axis({ type: 'value' }),
        series: (['known', 'unfamiliar', 'ambiguous'] as const).map((b) => ({
          name: t(BUCKET[b].labelKey), type: 'line', smooth: true, showSymbol: false, lineStyle: { width: 2 }, color: BUCKET[b].light,
          data: tr.activity_by_hour.filter((x) => x.bucket === b).map((x) => x.count),
        })),
      },
    ] as const;
  }, [tr, lang, t]);
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card i={4} title={t('overview.heat')}><Chart label={t('overview.heat')} option={heat} table={{ head: ['band', 'month', 'species'], rows: tr.richness_by_elev_month.map((x) => [x.elev_band, x.month, x.species]) }} /></Card>
      <Card i={5} title={t('overview.hours')}><Chart label={t('overview.hours')} option={hours} table={{ head: ['hour', 'bucket', 'count'], rows: tr.activity_by_hour.map((x) => [x.hour, x.bucket, x.count]) }} /></Card>
    </div>
  );
}

const ORDER = ['bullfrog', 'frog', 'toad', 'cricket', 'cicada', 'katydid', 'deer', 'muntjac', 'boar', 'squirrel'];

/** Hero: pick a known call, hear it, and watch the animal make it. */
function Featured({ rows }: { rows: ObservationSummary[] }) {
  const { t } = useTranslation();
  const picks = useMemo(() => {
    const best = new Map<string, ObservationSummary>();
    for (const r of rows) {
      if (r.bucket !== 'known' || !r.modalities.audio?.present || !r.headline_species) continue;
      const k = r.headline_species.key, cur = best.get(k);
      if (!cur || (r.p ?? 0) > (cur.p ?? 0)) best.set(k, r);
    }
    const rank = (r: ObservationSummary) => { const i = ORDER.indexOf(planOf(r.headline_species) ?? ''); return i < 0 ? 99 : i; };
    return [...best.values()].sort((a, b) => rank(a) - rank(b)).slice(0, 7);
  }, [rows]);
  const [id, setId] = useState(picks[0]?.id);
  const q = useApi<Observation>(`/observations/${id}`, !!id);
  const p = usePlayer();
  const o = q.data, audio = o?.audio;
  const species = o?.fusion.top[0]?.species;
  const subject = useMemo(() => (o ? subjectFor(o.fusion.bucket, BUCKET[o.fusion.bucket].light, species, o.taxonomy_placement) : null), [o, species]);
  const mine = !!audio && p.url === audio.clip_url;
  const choose = (r: ObservationSummary) => { setId(r.id); usePlayer.getState().stop(); };
  if (!picks.length) return null;
  return (
    <div className="rise relative" style={{ ['--i' as string]: 2 }}>
      <AnimalStage subject={subject} urls={audio ? [audio.clip_url] : []} className="h-[min(66vh,620px)]">
        <div className="absolute left-4 top-3">{o && <StageCaption bucket={o.fusion.bucket} species={species} subject={subject} />}</div>
        {audio && (
          <button className="btn btn-primary absolute bottom-3 left-4 !px-4 !py-2" onClick={() => void p.toggle(audio.clip_url, o.id)}>
            {mine && p.playing ? <Pause size={14} /> : <Play size={14} />}{mine && p.playing ? t('stage.pause') : t('stage.listen')}
          </button>
        )}
      </AnimalStage>
      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        <span className="mr-1 text-xs text-ink-2">{t('stage.featured')}</span>
        {picks.map((r) => (
          <button key={r.id} onClick={() => choose(r)} aria-pressed={r.id === id}
            className={`chip !text-[13px] transition-colors ${r.id === id ? '!border-brand-700 !text-ink-1' : 'hover:!text-ink-1'}`}>{r.headline_species!.common}</button>
        ))}
      </div>
    </div>
  );
}
