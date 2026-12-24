import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { axis, Chart } from '@/components/ui/Chart';
import { Card, PageTitle } from '@/components/ui/layout';
import { Query } from '@/components/ui/states';
import { BUCKET, BUCKETS, INK } from '@/lib/buckets';
import { pct } from '@/lib/format';
import { useApi, useCountUp, useSeen } from '@/lib/hooks';
import { openSet } from '@/lib/openset';
import type { Metrics } from '@/lib/types';

export default function Trust() {
  const { t } = useTranslation();
  const q = useApi<Metrics>('/metrics');
  return (
    <div>
      <PageTitle tag={t('trust.tag')} title={t('nav.trust')} sub={t('trust.sub')} />
      <Query q={q}>{(m) => <Report m={m} />}</Query>
    </div>
  );
}

function Row({ id, value, set, i }: { id: string; value: number; set: string; i: number }) {
  const { t } = useTranslation();
  const v = useCountUp(value);
  return (
    <tr className="rise border-t border-hairline transition-colors hover:bg-mist" style={{ ['--i' as string]: i }}>
      <td className="py-2.5 pl-4 pr-2 font-mono text-ink-2 tabular-nums">{i + 1}</td>
      <td className="whitespace-nowrap py-2.5 pr-4 font-medium">{t(`metric.${id}.name`)}</td>
      <td className="py-2.5 pr-4">
        <span className="flex items-center gap-3">
          <span className="w-14 font-mono font-semibold tabular-nums">{v.toFixed(value < 0.1 ? 3 : 2)}</span>
          <span className="h-1 w-24 rounded-full bg-mist"><span className="grow-x block h-full rounded-full bg-brand-700" style={{ width: `${Math.min(1, value) * 100}%`, ['--i' as string]: i }} /></span>
        </span>
      </td>
      <td className="py-2.5 pr-4 text-ink-2">{t(`metric.${id}.def`)}</td>
      <td className="py-2.5 pr-4"><span className="chip">{t(`trust.set.${set}`)}</span></td>
    </tr>
  );
}

/** Each trained model in its own final test. */
function Models({ models }: { models: NonNullable<Metrics['models']> }) {
  const { t } = useTranslation();
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      {models.map((c, i) => (
        <Card key={c.id} i={i} title={t(`models.${c.id}.name`)}>
          <p className="-mt-2 mb-3 text-ink-2">{t(`models.${c.id}.test`)}</p>
          <dl className="space-y-2">
            {c.scores.map((s, k) => (
              <div key={s.key} className="relative flex items-baseline justify-between gap-3 border-b border-hairline pb-2">
                <span aria-hidden className="grow-x absolute -bottom-px left-0 h-px bg-brand-700" style={{ width: pct(s.value), ['--i' as string]: k * 2 }} />
                <dt>{t(`models.score.${s.key}`)}</dt>
                <dd className="whitespace-nowrap text-right tabular-nums"><span className="font-semibold">{(s.value * 100).toFixed(1)}%</span>
                  <span className="block text-xs text-ink-2">{s.low !== undefined && s.high !== undefined && `${pct(s.low)}–${pct(s.high)} · `}n = {s.n.toLocaleString('en-IN')}</span></dd>
              </div>
            ))}
          </dl>
        </Card>
      ))}
    </div>
  );
}

function Report({ m }: { m: Metrics }) {
  const { t } = useTranslation();
  const [table, seen] = useSeen<HTMLElement>();
  const tiles: [string, number, string][] = [
    ['macro_f1', m.known.macro_f1, 'known'], ['auroc_near', m.open_set.auroc_near, 'near'], ['auroc_far', m.open_set.auroc_far, 'far'],
    ['fpr95', m.open_set.fpr95, 'mixed'], ['open_f1', m.open_set.open_f1, 'mixed'], ['false_known', m.open_set.false_known_rate, 'unknowns'],
    ['gcd_all', m.discovery.gcd_acc_all, 'discovery'], ['gcd_old', m.discovery.gcd_acc_old, 'discovery'], ['gcd_new', m.discovery.gcd_acc_new, 'discovery'],
    ['ami', m.discovery.ami, 'discovery'], ['ece', m.calibration.ece, 'known'],
  ];

  const options = useMemo(() => {
    const line = (name: string, data: number[][], color: string, extra = {}) => ({ name, type: 'line', data, color, symbolSize: 7, lineStyle: { width: 2 }, ...extra });
    const diag = line(t('trust.ideal'), [[0, 0], [1, 1]], INK.axis, { symbol: 'none', lineStyle: { type: 'dashed' } });
    const base = { grid: { left: 40, right: 16, top: 30, bottom: 40 }, tooltip: { trigger: 'axis' }, legend: { top: 0, textStyle: { color: INK.ink2 } } };
    const unknown = m.item_scores.filter((x) => x.is_unknown).map((x) => x.novelty);
    const known = m.item_scores.filter((x) => !x.is_unknown && !x.is_noise).map((x) => x.novelty);
    const share = (xs: number[], tau: number) => Math.round((xs.filter((v) => v >= tau).length / (xs.length || 1)) * 1000) / 1000;
    const roc = Array.from({ length: 101 }, (_, i) => [share(known, 1 - i / 100), share(unknown, 1 - i / 100)]);
    const unit = (name: string) => axis({ type: 'value', min: 0, max: 1, name, nameLocation: 'middle', nameGap: 26 });
    return {
      reliability: { ...base, xAxis: unit(t('trust.confidence')), yAxis: unit(''), series: [diag, line(t('trust.accuracy'), m.calibration.reliability.map((r) => [r.conf, r.acc]), INK.brand700)] },
      roc: { ...base, xAxis: unit(t('trust.fpr')), yAxis: unit(''), series: [diag, line(t('trust.roc'), roc, INK.brand700, { symbol: 'none', areaStyle: { opacity: 0.08 } })] },
      snr: {
        ...base, xAxis: axis({ type: 'value', name: 'SNR (dB)', nameLocation: 'middle', nameGap: 26 }), yAxis: axis({ type: 'value', min: 0, max: 1 }),
        series: [line(t('metric.open_f1.name'), m.robustness.map((r) => [r.snr_db, r.open_f1]), INK.brand700), line(t('trust.knownF1'), m.robustness.map((r) => [r.snr_db, r.known_f1]), BUCKET.unfamiliar.light)],
      },
    };
  }, [m, t]);

  return (
    <div className="space-y-4">
      {m.models && <><Models models={m.models} /><p className="pt-2 text-ink-2">{t('models.pooled')}</p></>}
      <section ref={table} data-wait={!seen || undefined} className="card overflow-x-auto" data-story="metric-tiles">
        <table className="w-full text-left">
          <thead className="text-xs text-ink-2">
            <tr><th className="py-2.5 pl-4 pr-2 font-medium">#</th><th className="pr-4 font-medium">{t('trust.metric')}</th><th className="pr-4 font-medium">{t('trust.value')}</th><th className="pr-4 font-medium">{t('trust.meaning')}</th><th className="pr-4 font-medium">{t('trust.measuredOn')}</th></tr>
          </thead>
          <tbody>{tiles.map(([id, value, set], i) => <Row key={id} id={id} value={value} set={set} i={i} />)}</tbody>
        </table>
      </section>
      <Thresholds m={m} />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card i={2} tag={t('trust.reliability')}><Chart label={t('trust.reliability')} option={options.reliability} table={{ head: ['conf', 'acc', 'n'], rows: m.calibration.reliability.map((r) => [r.conf, r.acc, r.n]) }} /></Card>
        <Card i={3} tag={t('trust.roc')}><Chart label={t('trust.roc')} option={options.roc} /><p className="mt-1 font-mono text-xs text-ink-2">AUROC near {m.open_set.auroc_near.toFixed(2)} · far {m.open_set.auroc_far.toFixed(2)}</p></Card>
        <Card i={4} tag={t('trust.robustness')}><Chart label={t('trust.robustness')} option={options.snr} table={{ head: ['SNR', 'open F1', 'known F1'], rows: m.robustness.map((r) => [r.snr_db, r.open_f1, r.known_f1]) }} /></Card>
      </div>
      <Card i={5} tag={t('trust.ablations')}>
        <table className="w-full text-left">
          <thead><tr className="tag border-b border-axis"><th className="py-1">{t('trust.component')}</th><th>{t('trust.variant')}</th><th>{t('trust.metric')}</th><th className="w-1/2">{t('trust.value')}</th></tr></thead>
          <tbody>
            {m.ablations.map((a, i) => (
              <tr key={a.name + a.variant} className="border-b border-hairline">
                <td className="py-1.5">{a.name}</td><td>{a.variant}</td><td className="font-mono text-xs">{a.metric}</td>
                <td><span className="flex items-center gap-2"><span className="h-2 flex-1 rounded-full bg-hairline"><span className="grow-x block h-full rounded-full bg-brand-700" style={{ width: pct(a.value), ['--i' as string]: i }} /></span><span className="font-mono text-xs">{a.value.toFixed(2)}</span></span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <p className="rounded-card border border-status-warning bg-surface-1 p-3">{t('trust.leakage')}</p>
    </div>
  );
}

/** Drag a threshold and the test items re-sort into buckets live. */
function Thresholds({ m }: { m: Metrics }) {
  const { t } = useTranslation();
  const [tau, setTau] = useState({ novel: m.thresholds.tau_novel, noise: m.thresholds.tau_noise });
  const r = useMemo(() => openSet(m.item_scores, tau.novel, tau.noise), [m, tau]);
  const bins = useMemo(() => Array.from({ length: 40 }, (_, i) => {
    const inBin = m.item_scores.filter((x) => !x.is_noise && Math.min(39, Math.floor(x.novelty * 40)) === i);
    return { known: inBin.filter((x) => !x.is_unknown).length, unknown: inBin.filter((x) => x.is_unknown).length };
  }), [m]);
  const max = Math.max(...bins.map((b) => b.known + b.unknown), 1);

  return (
    <Card i={1} tag={t('trust.thresholdTag')} title={t('trust.threshold')} aside={<button className="btn" onClick={() => setTau({ novel: m.thresholds.tau_novel, noise: m.thresholds.tau_noise })}>{t('whatif.reset')}</button>}>
      <div className="grid gap-5 lg:grid-cols-[2fr_1fr]">
        <div>
          <div className="relative flex h-36 items-end gap-px">
            {bins.map((b, i) => (
              <div key={i} className="flex flex-1 flex-col justify-end" style={{ height: '100%' }}>
                <span style={{ height: `${(b.unknown / max) * 100}%`, background: BUCKET.unfamiliar.light, opacity: (i + 0.5) / 40 >= tau.novel ? 1 : 0.3 }} />
                <span style={{ height: `${(b.known / max) * 100}%`, background: BUCKET.known.light, opacity: (i + 0.5) / 40 >= tau.novel ? 0.3 : 1 }} />
              </div>
            ))}
            <span className="absolute -top-2 bottom-0 w-0.5 rounded-full bg-ink-1" style={{ left: pct(tau.novel) }} />
          </div>
          <input type="range" min={0} max={1} step={0.005} value={tau.novel} onChange={(e) => setTau((x) => ({ ...x, novel: Number(e.target.value) }))} className="w-full accent-brand-700" aria-label="τ novel" />
          <p className="flex flex-wrap justify-between gap-2 text-xs">
            <span className="font-mono">τ novel {tau.novel.toFixed(2)} <span className="text-ink-2">({t('trust.default')} {m.thresholds.tau_novel.toFixed(2)})</span></span>
            <span className="flex gap-3"><span style={{ borderBottom: `3px solid ${BUCKET.known.light}` }}>{t('trust.trulyKnown')}</span><span style={{ borderBottom: `3px solid ${BUCKET.unfamiliar.light}` }}>{t('trust.trulyUnknown')}</span></span>
          </p>
          <label className="mt-3 flex items-center gap-2 font-mono text-xs">τ noise {tau.noise.toFixed(2)}
            <input type="range" min={0} max={1} step={0.01} value={tau.noise} onChange={(e) => setTau((x) => ({ ...x, noise: Number(e.target.value) }))} className="flex-1 accent-brand-700" />
          </label>
        </div>
        <dl className="space-y-2" aria-live="polite">
          {([[t('trust.recall'), r.recall], [t('metric.false_known.name'), r.falseKnown], [t('metric.open_f1.name'), r.f1]] as const).map(([k, v]) => (
            <div key={k} className="flex items-baseline justify-between border-b border-hairline"><dt>{k}</dt><dd className="font-mono text-2xl font-semibold tabular-nums">{pct(v)}</dd></div>
          ))}
          <div className="flex flex-wrap gap-2 font-mono text-xs">{BUCKETS.filter((b) => (r.counts as Partial<Record<string, number>>)[b]).map((b) => <span key={b}>{t(BUCKET[b].labelKey)}: {r.counts[b as keyof typeof r.counts]}</span>)}</div>
          <p className="tag">{t('trust.recomputed')}</p>
        </dl>
      </div>
    </Card>
  );
}
