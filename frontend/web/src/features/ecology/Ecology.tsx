import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { BucketBadge } from '@/components/evidence/badges';
import { axis, Chart } from '@/components/ui/Chart';
import { Card, PageTitle } from '@/components/ui/layout';
import { EmptyState, Query } from '@/components/ui/states';
import { BUCKET, INK, SEQ } from '@/lib/buckets';
import { date, metres, siteName } from '@/lib/format';
import { useApi } from '@/lib/hooks';
import type { Trends } from '@/lib/types';

export default function Ecology() {
  const { t } = useTranslation();
  const q = useApi<Trends>('/trends');
  return (
    <div>
      <PageTitle tag={t('eco.tag')} title={t('nav.ecology')} sub={t('eco.sub')} />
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
    const months = Array.from({ length: 12 }, (_, i) => new Intl.DateTimeFormat(i18n.language, { month: 'short' }).format(new Date(2026, i, 1)));
    const values = d.richness_by_elev_month.map((x) => x.species);
    return {
      elev: {
        grid, tooltip: { trigger: 'axis' }, xAxis: axis({ type: 'value', scale: true, name: 'm', nameLocation: 'middle', nameGap: 22 }), yAxis: axis({ type: 'value' }),
        series: [{ type: 'line', smooth: true, symbolSize: 8, color: INK.brand700, areaStyle: { opacity: 0.12 }, data: d.richness_by_elev.map((x) => [x.elev_m, x.species]) }],
      },
      heat: {
        grid: { left: 80, right: 8, top: 8, bottom: 64 }, tooltip: {}, xAxis: axis({ type: 'category', data: months }), yAxis: axis({ type: 'category', data: bands }),
        visualMap: { min: Math.min(...values), max: Math.max(...values), orient: 'horizontal', left: 'center', bottom: 0, inRange: { color: SEQ }, itemHeight: 90, itemWidth: 10, text: [String(Math.max(...values)), String(Math.min(...values))] },
        series: [{ type: 'heatmap', data: d.richness_by_elev_month.map((x) => [x.month - 1, bands.indexOf(x.elev_band), x.species]), itemStyle: { borderColor: INK.surface, borderWidth: 2 } }],
      },
      hours: (['known', 'unfamiliar', 'ambiguous'] as const).map((b) => ({
        bucket: b,
        option: {
          grid: { left: 28, right: 6, top: 8, bottom: 22 }, tooltip: {}, xAxis: axis({ type: 'category', data: Array.from({ length: 24 }, (_, h) => h) }), yAxis: axis({ type: 'value', minInterval: 1 }),
          series: [{ type: 'bar', color: BUCKET[b].light, itemStyle: { borderRadius: [3, 3, 0, 0] }, data: d.activity_by_hour.filter((x) => x.bucket === b).map((x) => x.count) }],
        },
      })),
      iucn: {
        grid: { left: 60, right: 30, top: 8, bottom: 24 }, tooltip: {}, xAxis: axis({ type: 'value' }), yAxis: axis({ type: 'category', inverse: true, data: IUCN.filter((k) => d.iucn[k]) }),
        series: [{ type: 'bar', color: INK.brand700, barMaxWidth: 22, label: { show: true, position: 'right', color: INK.ink1, textBorderWidth: 0 }, itemStyle: { borderRadius: [0, 4, 4, 0] }, data: IUCN.filter((k) => d.iucn[k]).map((k) => d.iucn[k]) }],
      },
    };
  }, [d, i18n.language]);

  const scatter = (key: 'rain' | 'wind') => ({
    grid: { left: 40, right: 12, top: 16, bottom: 40 }, tooltip: {},
    xAxis: axis({ type: 'value', min: 0, max: 1, name: t(`audio.${key}`), nameLocation: 'middle', nameGap: 26 }), yAxis: axis({ type: 'value' }),
    series: [{ type: 'scatter', color: INK.brand700, symbolSize: 9, itemStyle: { opacity: 0.65 }, data: weather.map((x) => [x[key], x.detections]) }],
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <select className="field" value={site} onChange={(e) => setSite(e.target.value)} aria-label={t('feed.site')}><option value="">{t('feed.anySite')}</option>{sites.map((s) => <option key={s} value={s}>{siteName(s)}</option>)}</select>
        {days.length > 0 && <select className="field" value={day} onChange={(e) => setDay(e.target.value)} aria-label={t('eco.date')}><option value="">{t('eco.anyDate')}</option>{days.map((s) => <option key={s} value={s}>{date(`${s}T12:00:00+05:30`)}</option>)}</select>}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card tag={t('eco.elev')}><Chart label={t('eco.elev')} option={fixed.elev} table={{ head: ['m', 'species'], rows: d.richness_by_elev.map((x) => [x.elev_m, x.species]) }} /></Card>
        <Card i={1} tag={t('overview.heat')}><Chart label={t('overview.heat')} option={fixed.heat} table={{ head: ['band', 'month', 'species'], rows: d.richness_by_elev_month.map((x) => [x.elev_band, x.month, x.species]) }} /></Card>
      </div>
      <Card i={2} tag={t('overview.hours')}>
        <div className="grid gap-3 md:grid-cols-3">{fixed.hours.map((h) => <div key={h.bucket}><BucketBadge bucket={h.bucket} size="sm" /><Chart height={150} label={t(BUCKET[h.bucket].labelKey)} option={h.option} /></div>)}</div>
      </Card>
      <div className={`grid gap-4 ${hasWeather ? 'lg:grid-cols-3' : ''}`}>
        {hasWeather && (['rain', 'wind'] as const).map((k, i) => <Card key={k} i={3 + i} tag={t(`eco.${k}`)}><Chart label={t(`eco.${k}`)} option={scatter(k)} table={{ head: ['date', 'site', k, 'detections'], rows: weather.map((x) => [x.date, x.site_id, x[k], x.detections]) }} /></Card>)}
        <Card i={5} tag={t('eco.iucn')}><Chart height={hasWeather ? 240 : 170} label={t('eco.iucn')} option={fixed.iucn} /></Card>
      </div>
      <Card i={6} tag={t('eco.anomalies')} title={t('eco.anomaliesHint')}>
        {anomalies.length === 0 ? <EmptyState title={t('feed.empty')} /> : (
          <table className="w-full text-left">
            <thead><tr className="tag border-b border-axis"><th className="py-1">ID</th><th>{t('feed.site')}</th><th>{t('eco.elevation')}</th><th>{t('eco.date')}</th><th>{t('eco.bucket')}</th></tr></thead>
            <tbody>{(all ? anomalies : anomalies.slice(0, 10)).map((a) => <tr key={a.id} className="border-b border-hairline hover:bg-plane"><td className="py-1.5 font-mono"><Link className="underline" to={`/obs/${a.id}`} viewTransition>{a.id}</Link></td><td>{siteName(a.site_id)}</td><td>{a.location_blur_m === undefined ? metres(a.elevation_m) : t('eco.hidden')}</td><td>{date(a.recorded_at)}</td><td><BucketBadge bucket={a.bucket} size="sm" /></td></tr>)}</tbody>
          </table>
        )}
        {anomalies.length > 10 && <button className="btn mt-3" onClick={() => setAll((v) => !v)}>{all ? t('eco.fewer') : t('eco.all', { n: anomalies.length })}</button>}
      </Card>
    </div>
  );
}
