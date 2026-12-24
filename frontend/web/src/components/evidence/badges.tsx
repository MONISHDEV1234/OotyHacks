import { AudioLines, Camera, Table2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { BUCKET } from '@/lib/buckets';
import { bandOf, pct, sim } from '@/lib/format';
import type { Band, Bucket, Modality, PriorityBreakdown, Species } from '@/lib/types';

/** Icon + label always; tinted background; text in primary ink (doc 03 §1.1). */
export function BucketBadge({ bucket, size = 'md', showLabel = true }: { bucket: Bucket; size?: 'sm' | 'md' | 'lg'; showLabel?: boolean }) {
  const { t } = useTranslation();
  const { icon: Icon, labelKey } = BUCKET[bucket];
  const color = `var(--color-bucket-${bucket})`;
  const pad = size === 'lg' ? 'px-3.5 py-1.5 text-base gap-2' : size === 'sm' ? 'pl-1.5 pr-2.5 py-0.5 text-[13px] gap-1.5' : 'pl-2 pr-3 py-1 text-sm gap-1.5';
  return (
    <span className={`inline-flex items-center whitespace-nowrap rounded-full border font-medium ${pad}`}
      style={{ borderColor: `color-mix(in oklab, ${color} 45%, transparent)`, background: `color-mix(in oklab, ${color} 14%, var(--color-surface-1))` }}
      title={t(labelKey)} aria-label={t(labelKey)}>
      <Icon size={size === 'lg' ? 18 : 14} style={{ color }} aria-hidden />
      {showLabel && t(labelKey)}
    </span>
  );
}

export function Confidence({ p, band, set, names }: { p?: number; band?: Band; set?: string[]; names?: Record<string, string> }) {
  const { t } = useTranslation();
  if (p === undefined) return <span className="text-ink-2">n/a</span>;
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <span><b className="font-semibold">{pct(p)}</b> · {t(`band.${band ?? bandOf(p)}`)}</span>
      {set && set.length > 1 && (
        <span className="inline-flex flex-wrap items-center gap-1 text-xs text-ink-2">
          {t('band.set')}{set.map((s) => <span key={s} className="rounded-md bg-surface-3 px-1.5 text-ink-1">{names?.[s] ?? s}</span>)}
        </span>
      )}
    </span>
  );
}

export function ClosestKnown({ species, similarity, threshold }: { species: Species; similarity: number; threshold: number }) {
  const { t } = useTranslation();
  return (
    <div className="rounded-control bg-plane/55 p-4">
      <p>{t('closest.line', { name: species.common, sim: sim(similarity), threshold: sim(threshold) })}</p>
      <div className="relative mt-3 h-2 rounded-full bg-surface-3" role="img" aria-label={t('closest.aria', { sim: sim(similarity), threshold: sim(threshold) })}>
        <div className="grow-x h-full rounded-full bg-bucket-unfamiliar" style={{ width: pct(similarity) }} />
        <div className="absolute -top-1 h-4 w-0.5 rounded-full bg-ink-1" style={{ left: pct(threshold) }} />
      </div>
    </div>
  );
}

const MOD_ICON = { audio: AudioLines, image: Camera, tabular: Table2 };
export function ModalityIcon({ modality, present, weight }: { modality: Modality; present: boolean; weight?: number }) {
  const { t } = useTranslation();
  const Icon = MOD_ICON[modality];
  const label = present ? `${t(`modality.${modality}`)}${weight !== undefined ? ` · w ${weight.toFixed(2)}` : ''}` : t('modality.absent', { m: t(`modality.${modality}`) });
  return (
    <span className="relative inline-flex size-6 items-center justify-center" title={label} role="img" aria-label={label}>
      <Icon size={17} className={present ? 'text-ink-1' : 'text-axis'} aria-hidden />
      {!present && <span className="absolute h-px w-5 -rotate-45 bg-axis" />}
    </span>
  );
}

export function WeightBar({ value, label }: { value: number; label: string }) {
  return (
    <div className="flex items-center gap-2" title={label}>
      <span className="tag w-16 shrink-0">{label}</span>
      <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-3">
        <span className="block h-full rounded-full bg-brand-700 transition-[width] duration-200 ease-out" style={{ width: pct(value) }} />
      </span>
      <span className="w-9 text-right text-sm">{value.toFixed(2)}</span>
    </div>
  );
}

/** How far the sound and the photo contradict each other, with the point from which it counts as a conflict. */
export function ConflictMeter({ value, threshold }: { value: number; threshold: number }) {
  const { t } = useTranslation();
  const strong = value >= threshold, key = strong ? 'conflict.strong' : value >= threshold / 2 ? 'conflict.some' : 'conflict.agree';
  return (
    <div>
      <p className="flex items-baseline justify-between gap-3"><span className="font-medium">{t(key)}</span><span className="text-sm text-ink-2" title={t('conflict.title')}>{value.toFixed(2)}</span></p>
      <div className="relative mt-2.5 h-2 rounded-full bg-surface-3" role="meter" aria-valuenow={value} aria-valuemin={0} aria-valuemax={1} aria-label={t('conflict.title')}>
        <div className={`h-full rounded-full transition-[width] duration-300 ${strong ? 'bg-status-warning' : 'bg-brand-700'}`} style={{ width: pct(Math.min(1, value)) }} />
        <div className="absolute -top-1 h-4 w-0.5 rounded-full bg-ink-1" style={{ left: pct(threshold) }} />
      </div>
      <p className="mt-2 flex justify-between text-xs text-ink-3"><span>{t('conflict.low')}</span><span>{t('conflict.high')}</span></p>
    </div>
  );
}

export const PRIORITY_PARTS = ['novelty', 'recurrence', 'ecological_anomaly', 'signal_clarity', 'cross_modal_support', 'iucn_weight'] as const;
/** Six one-hue bars, always in the same order (doc 03 §4). */
export function ScoreBreakdown({ priority, labels = false }: { priority: PriorityBreakdown; labels?: boolean }) {
  const { t } = useTranslation();
  if (labels) {
    return (
      <div className="space-y-1.5">
        {PRIORITY_PARTS.map((k, i) => (
          <div key={k} className="flex items-center gap-2">
            <span className="w-40 shrink-0 text-ink-2">{t(`priority.${k}`)}</span>
            <span className="h-2 flex-1 rounded-full bg-surface-3"><span className="grow-x block h-full rounded-full bg-brand-700" style={{ width: pct(priority[k]), ['--i' as string]: i }} /></span>
            <span className="w-9 text-right text-sm">{priority[k].toFixed(2)}</span>
          </div>
        ))}
      </div>
    );
  }
  return (
    <span className="inline-flex h-7 items-end gap-0.5">
      {PRIORITY_PARTS.map((k) => (
        <span key={k} className="w-2 rounded-t bg-brand-700" style={{ height: `${Math.max(8, priority[k] * 100)}%` }}
          title={`${t(`priority.${k}`)} ${priority[k].toFixed(2)}`} />
      ))}
    </span>
  );
}

/** Investigation priority out of 100, as a number with a short bar. */
export function PriorityMeter({ score }: { score: number }) {
  const { t } = useTranslation();
  return (
    <span className="flex items-center gap-2.5" title={t('priority.title')}>
      <b className="w-6 font-semibold tabular-nums">{Math.round(score)}</b>
      <span className="h-1 w-14 overflow-hidden rounded-full bg-surface-3"><span className="block h-full rounded-full bg-brand-700" style={{ width: `${Math.min(100, score)}%` }} /></span>
    </span>
  );
}

export function PriorityPill({ score }: { score?: number }) {
  const { t } = useTranslation();
  if (score === undefined) return null;
  return <span className="chip" title={t('priority.title')}><span className="text-ink-2">{t('feed.byPriority')}</span><b className="font-semibold tabular-nums">{Math.round(score)}</b></span>;
}

/** A modality this observation does not have: one quiet line, so the evidence that exists gets the room. */
export function MissingModality({ modality }: { modality: Modality }) {
  const { t } = useTranslation();
  const Icon = MOD_ICON[modality];
  return (
    <div className="flex items-center gap-3 rounded-card border border-dashed border-axis/70 px-6 py-4 text-ink-2">
      <Icon size={16} className="shrink-0 text-axis" aria-hidden />
      <p>{t('missing.line', { m: t(`modality.${modality}`).toLowerCase() })}</p>
    </div>
  );
}
