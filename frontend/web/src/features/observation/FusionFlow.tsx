// Evidence streams into the decision: stroke width is the fusion weight w_m, a missing stream goes dry.
import { useTranslation } from 'react-i18next';
import { BUCKET } from '@/lib/buckets';
import type { Bucket } from '@/lib/types';

export function FusionFlow({ weights, bucket }: { weights: { audio?: number; image?: number }; bucket: Bucket }) {
  const { t } = useTranslation();
  return (
    <svg viewBox="0 0 300 110" className="w-full" role="img" aria-label={t('fusion.aria', { a: (weights.audio ?? 0).toFixed(2), i: (weights.image ?? 0).toFixed(2), b: t(BUCKET[bucket].labelKey) })}>
      {(['audio', 'image'] as const).map((m, i) => {
        const w = weights[m] ?? 0, y = i ? 86 : 24, d = `M72 ${y} C140 ${y} 140 55 208 55`;
        return (
          <g key={m}>
            <path d={d} fill="none" stroke="var(--color-hairline)" strokeWidth={2 + w * 10} strokeLinecap="round" style={{ transition: 'stroke-width .4s ease-out' }} />
            {w > 0 && <path d={d} fill="none" stroke="var(--color-brand-700)" strokeWidth={1 + w * 5} strokeDasharray="3 11" strokeLinecap="round" style={{ transition: 'stroke-width .4s ease-out' }}>
              <animate attributeName="stroke-dashoffset" from="14" to="0" dur={`${1.4 - w}s`} repeatCount="indefinite" />
            </path>}
            <text x="0" y={y - 3} fontSize="11" fill="var(--color-ink-1)">{t(`modality.${m}`)}</text>
            <text x="0" y={y + 11} fontSize="10" fill="var(--color-ink-2)" fontFamily="var(--font-mono)">w {w.toFixed(2)}</text>
          </g>
        );
      })}
      <circle key={bucket} cx="236" cy="55" r="26" fill={BUCKET[bucket].light} fillOpacity=".16" stroke={BUCKET[bucket].light} strokeWidth="3" className="stamp" style={{ transformOrigin: '236px 55px' }} />
      {(() => { const Icon = BUCKET[bucket].icon; return <Icon x={222} y={41} size={28} color="var(--color-ink-1)" aria-hidden />; })()}
    </svg>
  );
}
