// Ghost Population: a species stops being detected. Is it gone, or was it only missed?
import { TriangleAlert } from 'lucide-react';
import { useLayoutEffect, useRef, useState, type CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import { Card, PageTitle } from '@/components/ui/layout';
import { PanelError, Skeleton } from '@/components/ui/states';
import { ApiError } from '@/lib/api';
import { count, pct } from '@/lib/format';
import { EASE, reducedMotion, useApi, useFlip, useSeen } from '@/lib/hooks';
import type { GhostReport, GhostTrend } from '@/lib/types';

const CHANGES = ['probable_real_loss', 'misleading_probably_still_present', 'misleading_probably_never_present', 'unclear'] as const;
const TONE: Record<(typeof CHANGES)[number], string> = {
  probable_real_loss: 'bg-status-critical', misleading_probably_still_present: 'bg-brand-700',
  misleading_probably_never_present: 'bg-status-warning', unclear: 'bg-ink-3',
};
const points = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(Math.round(v * 100))}`;

export default function Ghost() {
  const { t } = useTranslation();
  const q = useApi<GhostReport>('/ghost');
  return (
    <div>
      <PageTitle title={t('ghost.title')} sub={t('ghost.sub')} />
      {q.data ? <Report r={q.data} /> : !q.error ? <Skeleton className="h-96" />
        : q.error instanceof ApiError && q.error.status === 404 ? <Idea />
          : <PanelError message={q.error.message} onRetry={() => void q.refetch()} />}
    </div>
  );
}

/** Before the model has run: the idea behind the page, as a picture. No numbers, because there are none yet. */
function Idea() {
  const { t } = useTranslation();
  const seen = [1, 1, 1, 0, 1, 1, 0, 0, 1, 0, 0, 0, 0, 0], x = (i: number) => 24 + i * 40, curve = 'M24 26C190 26 250 34 330 52S470 88 544 96';
  return (
    <Card title={t('ghost.none')} sub={t('ghost.noneHint')}>
      <div className="grid items-center gap-x-14 gap-y-8 lg:grid-cols-[3fr_2fr]">
        <svg viewBox="0 0 568 190" className="w-full" role="img" aria-label={t('ghost.idea.aria')}>
          <defs><linearGradient id="chance" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="var(--color-brand-700)" stopOpacity=".3" /><stop offset="1" stopColor="var(--color-brand-700)" stopOpacity="0" /></linearGradient></defs>
          <path d={`${curve}V118H24Z`} fill="url(#chance)" style={{ animation: 'fade-in .9s ease-out .7s both' }} />
          <path d={curve} fill="none" stroke="var(--color-brand-700)" strokeWidth={2.5} strokeLinecap="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1} style={{ animation: 'draw 1.4s ease-out .3s forwards' }} />
          <path d="M24 118H544" stroke="var(--color-axis)" />
          {seen.map((on, i) => <circle key={i} className="stamp" style={{ transformBox: 'fill-box', transformOrigin: 'center', animationDelay: `${i * 45}ms` }} cx={x(i)} cy={150} r={8} fill={on ? 'var(--color-ink-1)' : 'none'} stroke={on ? 'var(--color-ink-1)' : 'var(--color-axis)'} strokeWidth={2} />)}
          <text x="24" y="184" fontSize="13" fill="var(--color-ink-3)">{t('ghost.idea.first')}</text><text x="544" y="184" fontSize="13" textAnchor="end" fill="var(--color-ink-3)">{t('ghost.idea.last')}</text>
        </svg>
        <ul className="space-y-5">
          <li className="flex gap-4"><span aria-hidden className="mt-1 size-4 shrink-0 rounded-full bg-ink-1" /><span><b className="block font-semibold">{t('ghost.idea.seen')}</b><span className="text-ink-2">{t('ghost.idea.seenSub')}</span></span></li>
          <li className="flex gap-4"><span aria-hidden className="mt-1 size-4 shrink-0 rounded-full border-2 border-axis" /><span><b className="block font-semibold">{t('ghost.idea.missed')}</b><span className="text-ink-2">{t('ghost.idea.missedSub')}</span></span></li>
          <li className="flex gap-4"><span aria-hidden className="mt-2.5 h-1 w-4 shrink-0 rounded-full bg-brand-700" /><span><b className="block font-semibold">{t('ghost.idea.chance')}</b><span className="text-ink-2">{t('ghost.idea.chanceSub')}</span></span></li>
        </ul>
      </div>
      <p className="mt-8 text-[13px] text-ink-3">{t('ghost.idea.note')}</p>
    </Card>
  );
}

function Report({ r }: { r: GhostReport }) {
  const { t } = useTranslation();
  const n = CHANGES.reduce((a, k) => a + (r.site_changes[k] ?? 0), 0);
  const misleading = (r.site_changes.misleading_probably_still_present ?? 0) + (r.site_changes.misleading_probably_never_present ?? 0);
  return (
    <div className="space-y-4">
      <div className="grid gap-4 xl:grid-cols-12">
        <Card className="xl:col-span-7" title={t('ghost.changes', { n: count(n) })}>
          <div className="flex h-10 gap-[3px] overflow-hidden rounded-control" role="img" aria-label={CHANGES.map((k) => `${t(`ghost.change.${k}`)}: ${r.site_changes[k] ?? 0}`).join(', ')}>
            {CHANGES.map((k, i) => <span key={k} className={`${TONE[k]} grow-x block h-full`} style={{ '--i': i * 4, width: pct((r.site_changes[k] ?? 0) / Math.max(n, 1)) } as CSSProperties} />)}
          </div>
          <dl className="mt-4 grid gap-x-8 gap-y-3 sm:grid-cols-2">
            {CHANGES.map((k) => (
              <div key={k} className="flex items-baseline gap-3">
                <span aria-hidden className={`${TONE[k]} size-2.5 shrink-0 translate-y-px rounded-full`} />
                <dt className="flex-1">{t(`ghost.change.${k}`)}</dt>
                <dd className="text-lg font-semibold">{count(r.site_changes[k] ?? 0)}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-4 text-ink-2">{t('ghost.changesNote', { n: count(misleading), all: count(n) })}</p>
        </Card>
        <Card i={1} className="xl:col-span-5" title={t('ghost.score')}>
          <ul className="space-y-4">
            <Bar label={t('ghost.ours')} value={r.score.accuracy} note={`${pct(r.score.accuracy_low)}–${pct(r.score.accuracy_high)}`} strong />
            <Bar label={t('ghost.simple')} value={r.score.best_simple_rule} />
            <Bar label={t('ghost.found')} value={r.score.losses_found} note={t('ghost.ofLosses', { n: r.score.real_losses })} strong />
            <Bar label={t('ghost.correct')} value={r.score.losses_correct} strong />
          </ul>
          <p className="mt-4 text-ink-2">{t('ghost.scoreNote', { sites: r.score.labelled_sites, n: count(r.score.labels) })}</p>
        </Card>
      </div>
      <Trends r={r} />
      <Plan r={r} />
      <Card i={4} title={t('ghost.fixes')}>
        <ul className="grid gap-x-12 sm:grid-cols-2 xl:grid-cols-4">
          {Object.entries(r.data_fixes).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
            <li key={k} className="flex justify-between gap-3 border-b border-hairline py-2"><span className="text-ink-2">{t(`ghost.fix.${k}`, { defaultValue: k.replaceAll('_', ' ') })}</span><b className="font-semibold">{count(v)}</b></li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

function Bar({ label, value, note, strong = false }: { label: string; value: number; note?: string; strong?: boolean }) {
  return (
    <li>
      <p className="flex items-baseline justify-between gap-3"><span>{label}</span><span>{note && <span className="mr-2.5 text-[13px] text-ink-3">{note}</span>}<span className="font-semibold">{(value * 100).toFixed(1)}%</span></span></p>
      <span className="mt-1 block h-1.5 rounded-full bg-surface-3"><span className={`grow-x block h-full rounded-full ${strong ? 'bg-brand-700' : 'bg-ink-3'}`} style={{ width: pct(value) }} /></span>
    </li>
  );
}

/** Seen against corrected change, one row per species. The bar is the 90 % interval of the corrected change. */
function Trends({ r }: { r: GhostReport }) {
  const { t } = useTranslation();
  const regions = [...new Set(r.trends.map((x) => x.region))];
  const [region, setRegion] = useState(regions[0] ?? '');
  const rows = r.trends.filter((x) => x.region === region).sort((a, b) => a.corrected_change - b.corrected_change);
  const top = Math.max(0.1, ...r.trends.flatMap((x) => [x.seen_change, x.change_low, x.change_high].map(Math.abs)));
  const lim = Math.ceil(top * 10) / 10;
  const x = (v: number) => `${((v + lim) / (2 * lim)) * 100}%`;
  const last = r.periods.length - 1;
  const [table, seen] = useSeen<HTMLDivElement>(0.6);
  const body = useFlip<HTMLTableSectionElement>(rows.map((s) => s.species_id).join());
  return (
    <Card i={2} title={t('ghost.trends', { n: r.misleading_trends, all: r.trends.length })}
      aside={<div className="seg" role="group" aria-label={t('ghost.region')}>{regions.map((k) => <button key={k} aria-pressed={k === region} onClick={() => setRegion(k)}>{t(`ghost.regions.${k}`, { defaultValue: k })}</button>)}</div>}>
      <p className="mb-4 flex flex-wrap gap-x-6 gap-y-1 text-ink-2">
        <span className="flex items-center gap-2"><span className="size-2.5 rounded-full border-2 border-ink-2" />{t('ghost.seen')}</span>
        <span className="flex items-center gap-2"><span className="size-2.5 rounded-full bg-brand-700" />{t('ghost.corrected')}</span>
        <span className="flex items-center gap-2"><span className="h-1.5 w-6 rounded-full bg-brand-700/35" />{t('ghost.interval')}</span>
        <span className="flex items-center gap-2"><TriangleAlert size={13} className="text-status-warning" />{t('ghost.misleading')}</span>
      </p>
      <div ref={table} className="overflow-x-auto">
        <table className="w-full min-w-[720px] text-left">
          <thead className="text-[13px] text-ink-2">
            <tr>
              <th className="py-2 pr-4 font-medium">{t('ghost.species')}</th>
              <th className="w-1/2 py-2 font-medium"><span className="flex justify-between"><span>{points(-lim)}</span><span>{t('ghost.axis')}</span><span>{points(lim)}</span></span></th>
              <th className="py-2 pl-6 text-right font-medium">{t('ghost.seen')}</th><th className="py-2 pl-4 text-right font-medium">{t('ghost.corrected')}</th>
              <th className="py-2 pl-6 font-medium">{t('ghost.verdict')}</th>
            </tr>
          </thead>
          <tbody ref={body}>{rows.map((s, i) => <Row key={s.species_id} s={s} i={i} settled={seen} guild={r.species[s.species_id]} x={x} now={s.corrected_by_period[last] ?? 0} />)}</tbody>
        </table>
      </div>
      <p className="mt-3 text-ink-2">{t('ghost.trendsNote', { a: r.periods[0], b: r.periods[last] })}</p>
    </Card>
  );
}

/** A mark on the change axis. It slides whenever its value changes, so a correction or another region is seen as a move. */
function Mark({ left, width, i, className }: { left: string; width?: string; i: number; className: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const was = useRef({ left, width: width ?? '' });
  useLayoutEffect(() => {
    const from = was.current, to = { left, width: width ?? '' };
    was.current = to;
    if ((from.left === to.left && from.width === to.width) || reducedMotion()) return;
    const pick = (v: typeof to) => (width === undefined ? { left: v.left } : v);
    ref.current?.animate([pick(from), pick(to)], { duration: 1000, delay: 150 + i * 60, easing: EASE, fill: 'backwards' });
  }, [left, width, i]);
  return <span ref={ref} className={className} style={{ left, width }} />;
}

/** Until the table is on screen every species stands where the raw detections put it; then the corrected mark moves to its place. */
function Row({ s, i, settled, guild, x, now }: { s: GhostTrend; i: number; settled: boolean; guild?: string; x: (v: number) => string; now: number }) {
  const { t } = useTranslation();
  const to = settled ? s.corrected_change : s.seen_change, [lo, hi] = settled ? [s.change_low, s.change_high] : [s.seen_change, s.seen_change];
  const [a, b] = [Math.min(s.seen_change, to), Math.max(s.seen_change, to)];
  return (
    <tr data-flip={s.species_id} className="border-t border-hairline transition-colors hover:bg-surface-2">
      <td className="whitespace-nowrap py-2 pr-4"><span className="font-medium">{s.species_id}</span> <span className="text-ink-2">{guild && t(`ghost.guild.${guild}`, { defaultValue: guild.replaceAll('_', ' ') })}</span></td>
      <td className="py-2">
        <div className="relative h-6" title={t('ghost.now', { p: pct(now) })}>
          <span className="absolute inset-y-0 w-px bg-axis" style={{ left: x(0) }} />
          <Mark i={i} className="absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-brand-700/35" left={x(lo)} width={`calc(${x(hi)} - ${x(lo)})`} />
          <Mark i={i} className="absolute top-1/2 h-px bg-ink-2" left={x(a)} width={`calc(${x(b)} - ${x(a)})`} />
          <Mark i={i} className="absolute top-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-ink-2 bg-surface-1" left={x(s.seen_change)} />
          <Mark i={i} className="absolute top-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-brand-700" left={x(to)} />
        </div>
      </td>
      <td className="py-2 pl-6 text-right tabular-nums text-ink-2">{points(s.seen_change)}</td>
      <td className="py-2 pl-4 text-right font-semibold tabular-nums">{points(s.corrected_change)}</td>
      <td className="whitespace-nowrap py-2 pl-6">
        <span className="inline-flex items-center gap-2">{t(`ghost.verdicts.${s.verdict}`)}
          {s.seen_trend_misleading && <TriangleAlert size={13} className="text-status-warning" role="img" aria-label={t('ghost.misleading')} />}</span>
      </td>
    </tr>
  );
}

function Plan({ r }: { r: GhostReport }) {
  const { t } = useTranslation();
  const best = Math.max(...r.visits.map((v) => v.value), 1);
  return (
    <Card i={3} title={t('ghost.plan', { n: r.visits.length })} aside={<span className="chip">{t('ghost.budget', { spent: r.spent, budget: r.budget })}</span>}>
      <p className="mb-3 text-ink-2">{t('ghost.planNote', { region: t(`ghost.regions.${r.regions[0]?.region}`, { defaultValue: r.regions[0]?.region ?? '' }) })}</p>
      <div className="max-h-[28rem] overflow-auto">
        <table className="w-full min-w-[680px] text-left">
          <thead className="sticky top-0 z-10 bg-surface-1 text-[13px] text-ink-2">
            <tr><th className="py-2 pr-3 font-medium">#</th><th className="pr-4 font-medium">{t('ghost.site')}</th><th className="pr-4 font-medium">{t('ghost.region')}</th><th className="pr-4 text-right font-medium">{t('ghost.cost')}</th><th className="w-40 pr-6 font-medium">{t('ghost.value')}</th><th className="font-medium">{t('ghost.check')}</th></tr>
          </thead>
          <tbody>
            {r.visits.map((v, i) => (
              <tr key={v.site_id} className="border-t border-hairline transition-colors hover:bg-surface-2">
                <td className="py-2 pr-3 tabular-nums text-ink-2">{i + 1}</td>
                <td className="whitespace-nowrap pr-4 font-medium">{v.site_id}</td>
                <td className="pr-4 text-ink-2">{t(`ghost.regions.${v.region}`, { defaultValue: v.region })}</td>
                <td className="pr-4 text-right tabular-nums">{v.cost}</td>
                <td className="pr-6"><span className="block h-1.5 rounded-full bg-surface-3"><span className="grow-x block h-full rounded-full bg-brand-700" style={{ width: pct(v.value / best) }} /></span></td>
                <td className="py-2"><span className="flex flex-wrap gap-1.5">{v.check_first.map((c) => <span key={c.species_id} className="chip">{c.species_id} · {t('ghost.there', { p: pct(c.present_now_probability) })}</span>)}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
