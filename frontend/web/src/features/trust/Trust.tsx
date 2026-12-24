import { Info } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { axis, Chart } from '@/components/ui/Chart';
import { Card, PageTitle } from '@/components/ui/layout';
import { Slider } from '@/components/ui/Slider';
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
      <PageTitle title={t('nav.trust')} sub={t('trust.sub')} />
      <Query q={q}>{(m) => <Report m={m} />}</Query>
    </div>
  );
}

// the measures under the plain question each one answers; the last value says which test items it was measured on
const QUESTIONS = [
  ['stranger', [['auroc_far', 'far'], ['auroc_near', 'near'], ['open_f1', 'mixed'], ['fpr95', 'mixed'], ['false_known', 'unknowns']]],
  ['named', [['macro_f1', 'known'], ['ece', 'known']]],
  ['grouped', [['gcd_all', 'discovery'], ['gcd_old', 'discovery'], ['gcd_new', 'discovery'], ['ami', 'discovery']]],
] as const;
const LOWER = new Set(['fpr95', 'false_known', 'ece']); // the smaller, the better

function Measure({ id, value, set, i }: { id: string; value: number; set: string; i: number }) {
  const { t } = useTranslation();
  const v = useCountUp(value), low = LOWER.has(id);
  return (
    <li className="grid grid-cols-[1fr_auto] items-baseline gap-x-6 gap-y-0.5 border-t border-hairline py-4 first:border-t-0 first:pt-0 last:pb-0">
      <span className="flex flex-wrap items-baseline gap-x-2.5"><span className="font-medium">{t(`metric.${id}.name`)}</span><span className="text-[13px] text-ink-3">{t(`trust.set.${set}`)}</span></span>
      <span className="text-[1.375rem] font-semibold leading-none tracking-[-0.03em]">{v.toFixed(2)}</span>
      <span className="text-ink-2">{t(`metric.${id}.def`)}</span>
      <span className="flex w-24 items-center self-center"><span className="h-1.5 flex-1 rounded-full bg-surface-3"><span className={`grow-x block h-full rounded-full ${low ? 'bg-ink-3' : 'bg-brand-700'}`} style={{ width: `${Math.min(1, value) * 100}%`, ['--i' as string]: i }} /></span></span>
    </li>
  );
}

/** Each trained model in its own final test. */
function Models({ models }: { models: NonNullable<Metrics['models']> }) {
  const { t } = useTranslation();
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      {models.map((c, i) => (
        <Card key={c.id} i={i} title={t(`models.${c.id}.name`)} sub={t(`models.${c.id}.test`)}>
          <dl className="space-y-3.5">
            {c.scores.map((s, k) => (
              <div key={s.key} className="relative flex items-baseline justify-between gap-4 border-b border-hairline pb-3">
                <span aria-hidden className="grow-x absolute -bottom-px left-0 h-px bg-brand-700" style={{ width: pct(s.value), ['--i' as string]: k * 2 }} />
                <dt>{t(`models.score.${s.key}`)}</dt>
                <dd className="whitespace-nowrap text-right"><span className="text-lg font-semibold tracking-[-0.025em]">{(s.value * 100).toFixed(1)}%</span>
                  <span className="block text-[13px] text-ink-3">{s.low !== undefined && s.high !== undefined && `${pct(s.low)}–${pct(s.high)} · `}n = {s.n.toLocaleString('en-IN')}</span></dd>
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
  const value: Record<string, number> = {
    macro_f1: m.known.macro_f1, ece: m.calibration.ece, auroc_near: m.open_set.auroc_near, auroc_far: m.open_set.auroc_far, fpr95: m.open_set.fpr95, open_f1: m.open_set.open_f1,
    false_known: m.open_set.false_known_rate, gcd_all: m.discovery.gcd_acc_all, gcd_old: m.discovery.gcd_acc_old, gcd_new: m.discovery.gcd_acc_new, ami: m.discovery.ami,
  };

  const options = useMemo(() => {
    const line = (name: string, data: number[][], color: string, extra = {}) => ({ name, type: 'line', data, color, symbolSize: 7, lineStyle: { width: 2 }, ...extra });
    const diag = line(t('trust.ideal'), [[0, 0], [1, 1]], INK.axis, { symbol: 'none', lineStyle: { type: 'dashed' } });
    const base = { grid: { left: 34, right: 12, top: 34, bottom: 42 }, tooltip: { trigger: 'axis' }, legend: { top: 0, left: 0, itemWidth: 14, itemHeight: 8, textStyle: { color: INK.ink2, fontSize: 13 } } };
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
        series: [line(t('metric.open_f1.name'), m.robustness.map((r) => [r.snr_db, r.open_f1]), INK.brand700), line(t('trust.knownF1'), m.robustness.map((r) => [r.snr_db, r.known_f1]), INK.ink2)],
      },
    };
  }, [m, t]);

  return (
    <div className="space-y-4">
      {m.models && <><Models models={m.models} /><p className="pb-1 pt-6 text-ink-2">{t('models.pooled')}</p></>}
      <div ref={table} data-wait={!seen || undefined} className="grid items-start gap-4 lg:grid-cols-2" data-story="metric-tiles">
        {[QUESTIONS.slice(0, 1), QUESTIONS.slice(1)].map((column, c) => (
          <div key={c} className="space-y-4">
            {column.map(([q, list]) => (
              <Card key={q} i={c} title={t(`trust.q.${q}`)}>
                <ul>{list.map(([id, set], i) => <Measure key={id} id={id} value={value[id]!} set={set} i={i} />)}</ul>
              </Card>
            ))}
            {c === 0 && <p className="flex gap-3 rounded-card border border-hairline px-6 py-4 text-ink-2"><Info size={18} className="mt-0.5 shrink-0 text-status-warning" aria-hidden />{t('trust.leakage')}</p>}
          </div>
        ))}
      </div>
      <Thresholds m={m} />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card i={2} title={t('trust.reliability')} sub={t('trust.reliabilitySub')}><Chart label={t('trust.reliability')} option={options.reliability} table={{ head: ['conf', 'acc', 'n'], rows: m.calibration.reliability.map((r) => [r.conf, r.acc, r.n]) }} /></Card>
        <Card i={3} title={t('trust.roc')} sub={t('trust.rocSub')}><Chart label={t('trust.roc')} option={options.roc} /></Card>
        <Card i={4} title={t('trust.robustness')} sub={t('trust.robustnessSub')}><Chart label={t('trust.robustness')} option={options.snr} table={{ head: ['SNR', 'open F1', 'known F1'], rows: m.robustness.map((r) => [r.snr_db, r.open_f1, r.known_f1]) }} /></Card>
      </div>
      {m.ablations.length > 0 && (
        <Card i={5} title={t('trust.ablations')} sub={t('trust.ablationsSub')}>
          <ul className="grid gap-x-12 gap-y-4 md:grid-cols-2">
            {m.ablations.map((a, i) => (
              <li key={a.name + a.variant}>
                <p className="flex items-baseline justify-between gap-3"><span>{a.variant} <span className="text-[13px] text-ink-3">{a.name}, {a.metric.replaceAll('_', ' ')}</span></span><b className="font-semibold">{a.value.toFixed(2)}</b></p>
                <span className="mt-1.5 block h-1.5 rounded-full bg-surface-3"><span className="grow-x block h-full rounded-full bg-brand-700" style={{ width: pct(a.value), ['--i' as string]: i }} /></span>
              </li>
            ))}
          </ul>
        </Card>
      )}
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
    <Card i={1} title={t('trust.threshold')} sub={t('trust.thresholdSub')} aside={<button className="btn" onClick={() => setTau({ novel: m.thresholds.tau_novel, noise: m.thresholds.tau_noise })}>{t('whatif.reset')}</button>}>
      <div className="grid gap-x-12 gap-y-8 lg:grid-cols-[2fr_1fr]">
        <div>
          <p className="mb-4 flex flex-wrap gap-x-6 gap-y-1 text-ink-2">
            {([['known', 'trust.trulyKnown'], ['unfamiliar', 'trust.trulyUnknown']] as const).map(([b, k]) => <span key={b} className="flex items-center gap-2"><span className="size-2.5 rounded-full" style={{ background: BUCKET[b].light }} />{t(k)}</span>)}
          </p>
          <div className="relative flex h-44 items-end gap-[3px]" aria-hidden>
            {bins.map((b, i) => (
              <div key={i} className="flex h-full flex-1 flex-col justify-end gap-px">
                {b.unknown > 0 && <span className="rounded-t-[3px] transition-opacity duration-150" style={{ height: `${(b.unknown / max) * 100}%`, background: BUCKET.unfamiliar.light, opacity: (i + 0.5) / 40 >= tau.novel ? 1 : 0.3 }} />}
                {b.known > 0 && <span className={`transition-opacity duration-150 ${b.unknown ? '' : 'rounded-t-[3px]'}`} style={{ height: `${(b.known / max) * 100}%`, background: BUCKET.known.light, opacity: (i + 0.5) / 40 >= tau.novel ? 0.3 : 1 }} />}
              </div>
            ))}
            <span className="absolute -top-2 bottom-0 w-0.5 rounded-full bg-ink-1" style={{ left: pct2(tau.novel) }} />
            <span className={`absolute -top-3 whitespace-nowrap text-[13px] text-ink-2 ${tau.novel > 0.8 ? '-translate-x-full pr-3' : 'pl-3'}`} style={{ left: pct2(tau.novel) }}>{t('trust.beyond')}</span>
          </div>
          <Slider className="mt-2 w-full" value={tau.novel} step={0.005} label={t('trust.tauNovel')} onChange={(novel) => setTau((x) => ({ ...x, novel }))} />
          <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-2 text-ink-2">
            <span>{t('trust.tauNovel')} <b className="font-medium text-ink-1">{tau.novel.toFixed(2)}</b> <span className="text-ink-3">({t('trust.default')} {m.thresholds.tau_novel.toFixed(2)})</span></span>
            <span className="flex flex-1 items-center gap-3 whitespace-nowrap">{t('trust.tauNoise')} <b className="font-medium text-ink-1">{tau.noise.toFixed(2)}</b><Slider className="min-w-24 flex-1" value={tau.noise} label={t('trust.tauNoise')} onChange={(noise) => setTau((x) => ({ ...x, noise }))} /></span>
          </div>
        </div>
        <div aria-live="polite">
          <dl className="space-y-4">
            {([[t('trust.recall'), r.recall], [t('metric.false_known.name'), r.falseKnown], [t('metric.open_f1.name'), r.f1]] as const).map(([k, v]) => (
              <div key={k} className="flex items-baseline justify-between gap-4 border-b border-hairline pb-3"><dt className="text-ink-2">{k}</dt><dd className="text-[2rem] font-semibold leading-none tracking-[-0.045em]">{pct(v)}</dd></div>
            ))}
          </dl>
          <p className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-sm text-ink-2">{BUCKETS.filter((b) => (r.counts as Partial<Record<string, number>>)[b]).map((b) => <span key={b} className="flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: BUCKET[b].light }} />{t(BUCKET[b].labelKey)} {r.counts[b as keyof typeof r.counts]}</span>)}</p>
          <p className="mt-3 text-[13px] text-ink-3">{t('trust.recomputed')}</p>
        </div>
      </div>
    </Card>
  );
}
const pct2 = (v: number) => `${(v * 100).toFixed(2)}%`;
