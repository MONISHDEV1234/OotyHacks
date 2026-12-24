import { ArrowRight } from 'lucide-react';
import { useMemo, useState, type CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { BucketBadge } from '@/components/evidence/badges';
import { axis, Chart } from '@/components/ui/Chart';
import { Card, PageTitle } from '@/components/ui/layout';
import { Query } from '@/components/ui/states';
import { BUCKET, INK, SEQ } from '@/lib/buckets';
import { date, metres, pct, siteName } from '@/lib/format';
import { useApi } from '@/lib/hooks';
import type { Overview, Trends } from '@/lib/types';

export default function Ecology() {
  const { t } = useTranslation();
  const q = useApi<Trends>('/trends');
  return (
    <div>
      <PageTitle title={t('nav.ecology')} sub={t('eco.sub')} />
      <Query q={q}>{(d) => <Report d={d} />}</Query>
    </div>
  );
}

const IUCN = ['CR', 'EN', 'VU', 'NT', 'LC', 'DD', 'NE', 'Not set'];

function Report({ d }: { d: Trends }) {
  const { t, i18n } = useTranslation();
  const [site, setSite] = useState('');
  const [day, setDay] = useState('');
  const sites = [...new Set([...d.weather_vs_detection, ...d.anomalies].map((x) => x.site_id))].sort();
  const days = [...new Set(d.weather_vs_detection.map((x) => x.date))].sort();
  const weather = d.weather_vs_detection.filter((x) => (!site || x.site_id === site) && (!day || x.date === day));
  const hasWeather = d.weather_vs_detection.length > 0;
  const [all, setAll] = useState(false);
  const anomalies = d.anomalies.filter((x) => (!site || x.site_id === site) && (!day || x.recorded_at.startsWith(day)));

  const fixed = useMemo(() => {
    const grid = { left: 44, right: 28, top: 16, bottom: 34 };
    const bands = [...new Set(d.richness_by_elev_month.map((x) => x.elev_band))];
    // only the months with recordings: twelve columns would mostly be empty
    const used = d.richness_by_elev_month.map((x) => x.month), first = Math.min(...used), months = Array.from({ length: Math.max(...used) - first + 1 }, (_, i) => new Intl.DateTimeFormat(i18n.language, { month: 'long' }).format(new Date(2026, first - 1 + i, 1)));
    const busiest = Math.max(...d.activity_by_hour.filter((x) => x.bucket !== 'noise').map((x) => x.count), 1);
    const values = d.richness_by_elev_month.map((x) => x.species);
    return {
      elev: {
        grid, tooltip: { trigger: 'axis' }, xAxis: axis({ type: 'value', scale: true, name: 'm', nameLocation: 'middle', nameGap: 22 }), yAxis: axis({ type: 'value', minInterval: 1 }),
        series: [{ type: 'line', smooth: 0.35, symbolSize: 8, color: INK.brand700, lineStyle: { width: 2.5 }, areaStyle: { opacity: 0.14 }, data: d.richness_by_elev.map((x) => [x.elev_m, x.species]) }],
      },
      heat: {
        grid: { left: 92, right: 8, top: 8, bottom: 32 }, tooltip: {}, xAxis: axis({ type: 'category', data: months, axisLine: { show: false } }), yAxis: axis({ type: 'category', data: bands.map((b) => `${b} m`), axisLine: { show: false } }),
        visualMap: { show: false, min: Math.min(...values), max: Math.max(...values), inRange: { color: SEQ } },
        series: [{ type: 'heatmap', data: d.richness_by_elev_month.map((x) => ({ value: [x.month - first, bands.indexOf(x.elev_band), x.species], label: { color: (x.species - Math.min(...values)) / (Math.max(...values) - Math.min(...values) || 1) > 0.45 ? INK.plane : INK.ink1 } })), itemStyle: { borderColor: INK.surface, borderWidth: 3, borderRadius: 8 },
          label: { show: true, fontSize: 13, fontWeight: 600, formatter: (p: { value: number[] }) => String(p.value[2]) } }],
      },
      hours: (['known', 'unfamiliar', 'ambiguous'] as const).map((b) => ({
        bucket: b,
        option: {
          grid: { left: 28, right: 6, top: 8, bottom: 22 }, tooltip: {}, xAxis: axis({ type: 'category', data: Array.from({ length: 24 }, (_, h) => h), axisLabel: { color: INK.ink2, fontSize: 12, interval: 5 } }), yAxis: axis({ type: 'value', minInterval: 1, max: Math.ceil(busiest / 5) * 5 }),
          series: [{ type: 'bar', barCategoryGap: '28%', color: BUCKET[b].light, itemStyle: { borderRadius: [3, 3, 0, 0] }, data: d.activity_by_hour.filter((x) => x.bucket === b).map((x) => x.count) }],
        },
      })),
    };
  }, [d, i18n.language]);

  const scatter = (key: 'rain' | 'wind') => ({
    grid: { left: 40, right: 12, top: 16, bottom: 40 }, tooltip: {},
    xAxis: axis({ type: 'value', min: 0, max: 1, name: t(`audio.${key}`), nameLocation: 'middle', nameGap: 26 }), yAxis: axis({ type: 'value' }),
    series: [{ type: 'scatter', color: INK.brand700, symbolSize: 9, itemStyle: { opacity: 0.65 }, data: weather.map((x) => [x[key], x.detections]) }],
  });

  const names = useApi<Overview>('/overview').data?.sites;
  const nameOf = (id: string) => names?.find((x) => x.id === id)?.name ?? siteName(id);
  const listed = IUCN.filter((k) => d.iucn[k]), most = Math.max(...listed.map((k) => d.iucn[k]!), 1);
  const pick = (
    <div className="flex flex-wrap gap-2">
      <select className="field" value={site} onChange={(e) => setSite(e.target.value)} aria-label={t('feed.site')}><option value="">{t('feed.anySite')}</option>{sites.map((s) => <option key={s} value={s}>{nameOf(s)}</option>)}</select>
      {days.length > 0 && <select className="field" value={day} onChange={(e) => setDay(e.target.value)} aria-label={t('eco.date')}><option value="">{t('eco.anyDate')}</option>{days.map((s) => <option key={s} value={s}>{date(`${s}T12:00:00+05:30`)}</option>)}</select>}
    </div>
  );

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title={t('eco.elev')} sub={t('eco.elevSub')}><Chart height={260} label={t('eco.elev')} option={fixed.elev} table={{ head: ['m', 'species'], rows: d.richness_by_elev.map((x) => [x.elev_m, x.species]) }} /></Card>
        <Card i={1} title={t('overview.heat')} sub={t('eco.heatSub')}><Chart height={260} label={t('overview.heat')} option={fixed.heat} table={{ head: ['band', 'month', 'species'], rows: d.richness_by_elev_month.map((x) => [x.elev_band, x.month, x.species]) }} /></Card>
      </div>
      <Card i={2} title={t('overview.hours')} sub={t('eco.hoursSub')}>
        <div className="grid gap-x-8 gap-y-6 md:grid-cols-3">{fixed.hours.map((h) => <div key={h.bucket}><BucketBadge bucket={h.bucket} size="sm" /><div className="mt-3"><Chart height={170} label={t(BUCKET[h.bucket].labelKey)} option={h.option} /></div></div>)}</div>
      </Card>
      {hasWeather && (
        <>
          <div className="pt-4">{pick}</div>
          <div className="grid gap-4 lg:grid-cols-2">
            {(['rain', 'wind'] as const).map((k, i) => <Card key={k} i={3 + i} title={t(`eco.${k}`)}><Chart label={t(`eco.${k}`)} option={scatter(k)} table={{ head: ['date', 'site', k, 'detections'], rows: weather.map((x) => [x.date, x.site_id, x[k], x.detections]) }} /></Card>)}
          </div>
        </>
      )}
      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <Card i={5} title={t('eco.iucn')} sub={t('eco.iucnSub')}>
          <ul className="space-y-4">
            {listed.map((k, i) => (
              <li key={k}>
                <p className="flex justify-between gap-3"><span>{t(k === 'Not set' ? 'eco.iucnNone' : `iucn.${k}`)}</span><b className="font-semibold">{d.iucn[k]}</b></p>
                <span className="mt-1.5 block h-2 rounded-full bg-surface-3"><span className={`grow-x block h-full rounded-full ${k === 'Not set' ? 'bg-axis' : 'bg-brand-700'}`} style={{ width: pct(d.iucn[k]! / most), '--i': i } as CSSProperties} /></span>
              </li>
            ))}
          </ul>
        </Card>
        <Card i={6} title={t('eco.anomalies')} sub={t('eco.anomaliesHint')} aside={!hasWeather && pick} flush>
          {anomalies.length === 0 ? <p className="px-6 pb-6 text-ink-2">{t('eco.noneHere')}</p> : (
            <div className="overflow-x-auto">
              <table className="grid-table">
                <thead><tr><th>{t('eco.bucket')}</th><th>{t('feed.site')}</th><th>{t('eco.elevation')}</th><th>{t('eco.date')}</th><th className="w-12"><span className="sr-only">{t('sites.open')}</span></th></tr></thead>
                <tbody>{(all ? anomalies : anomalies.slice(0, 8)).map((a) => (
                  <tr key={a.id} className="group relative">
                    <td><BucketBadge bucket={a.bucket} size="sm" /></td>
                    <td><Link to={`/obs/${a.id}`} viewTransition className="cover-link">{nameOf(a.site_id)}</Link></td>
                    <td className="text-ink-2">{a.location_blur_m === undefined ? metres(a.elevation_m) : t('eco.hidden')}</td><td className="whitespace-nowrap text-ink-2">{date(a.recorded_at)}</td>
                    <td><ArrowRight size={16} aria-hidden className="text-ink-3 transition-[transform,color] duration-200 group-hover:translate-x-0.5 group-hover:text-ink-1" /></td>
                  </tr>))}</tbody>
              </table>
            </div>
          )}
          {anomalies.length > 8 && <button className="btn m-6 mt-3" onClick={() => setAll((v) => !v)}>{all ? t('eco.fewer') : t('eco.all', { n: anomalies.length })}</button>}
        </Card>
      </div>
    </div>
  );
}
