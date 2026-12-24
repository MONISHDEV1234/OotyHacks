// The decision as a ring: bucket colour, and the one number that decided it.
import { useTranslation } from 'react-i18next';
import { BUCKET } from '@/lib/buckets';
import { pct, sim } from '@/lib/format';
import type { Fusion } from '@/lib/types';

const R = 54, LEN = 2 * Math.PI * R;

export function Seal({ fusion, threshold }: { fusion: Fusion; id?: string; threshold: number }) {
  const { t } = useTranslation();
  const color = `var(--color-bucket-${fusion.bucket})`;
  const Icon = BUCKET[fusion.bucket].icon;
  // known: calibrated probability · unfamiliar: similarity to the closest known · otherwise no single number
  const value = fusion.bucket === 'known' ? fusion.top[0]?.p : fusion.bucket === 'unfamiliar' ? fusion.closest_known?.similarity : undefined;
  const text = value === undefined ? null : fusion.bucket === 'known' ? pct(value) : sim(value);
  const caption = fusion.bucket === 'known' ? t('seal.confidence') : fusion.bucket === 'unfamiliar' ? t('seal.similarity') : null;
  return (
    <svg key={fusion.bucket} viewBox="20 20 120 120" className="stamp size-32 shrink-0" role="img" aria-label={`${t(BUCKET[fusion.bucket].labelKey)}${text ? ` ${text}` : ''}`}>
      <circle cx="80" cy="80" r={R} fill="none" stroke="var(--color-surface-3)" strokeWidth="8" />
      <circle cx="80" cy="80" r={R} fill="none" stroke={color} strokeWidth="8" strokeLinecap="round" transform="rotate(-90 80 80)"
        strokeDasharray={LEN} strokeDashoffset={LEN * (1 - (value ?? 1))} style={{ animation: 'draw-ring 1.2s cubic-bezier(.2,.7,.2,1) .15s backwards' }} />
      {fusion.bucket === 'unfamiliar' && <line x1="80" y1="20" x2="80" y2="33" stroke="var(--color-ink-1)" strokeWidth="2" transform={`rotate(${threshold * 360} 80 80)`} />}
      {text ? (
        <>
          <text x="80" y="86" textAnchor="middle" fontSize="35" fontWeight="500" letterSpacing="-.5" fill="var(--color-ink-1)" fontFamily="var(--font-display)">{text}</text>
          <text x="80" y="107" textAnchor="middle" fontSize="15" fill="var(--color-ink-2)" fontFamily="var(--font-sans)">{caption}</text>
        </>
      ) : <Icon x={60} y={60} size={40} color={color} aria-hidden />}
    </svg>
  );
}
