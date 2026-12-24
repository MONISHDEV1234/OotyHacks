// Evidence being read: a scan line crosses a photo from the top, or a spectrogram along its time axis,
// and corner brackets close in on what the detector found.
import { useTranslation } from 'react-i18next';
import type { AudioEvidence, Box, ImageEvidence } from '@/lib/types';

/** Four corners around a box, in the picture's own pixels. */
export function Brackets({ box: { x, y, w, h }, strong = false, className = 'lock' }: { box: Pick<Box, 'x' | 'y' | 'w' | 'h'>; strong?: boolean; className?: string }) {
  const l = Math.min(w, h) * 0.2, r = x + w, b = y + h;
  return (
    <g className={className}>
      <rect x={x} y={y} width={w} height={h} fill="none" stroke="var(--color-light)" strokeOpacity={strong ? 0.6 : 0.22} strokeWidth={1} vectorEffect="non-scaling-stroke" />
      <path d={`M${x} ${y + l}V${y}H${x + l} M${r - l} ${y}H${r}V${y + l} M${r} ${b - l}V${b}H${r - l} M${x + l} ${b}H${x}V${b - l}`}
        fill="none" stroke="var(--color-light)" strokeWidth={strong ? 4 : 2.5} strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
    </g>
  );
}

/** A photo filling its tile. It clears from dark as the line passes, then the animal is framed. */
export function ReadPhoto({ image }: { image: ImageEvidence }) {
  const { t } = useTranslation();
  return (
    <>
      <img src={image.url} alt={t('image.alt')} className="absolute inset-0 size-full object-cover" />
      <span className="scan scan-cover scan-y" aria-hidden />
      <svg viewBox={`0 0 ${image.width} ${image.height}`} preserveAspectRatio="xMidYMid slice" className="absolute inset-0 size-full" aria-hidden>
        {image.boxes.map((b, i) => <Brackets key={i} box={b} />)}
      </svg>
    </>
  );
}

/** A spectrogram filling its tile. While its sound plays, it runs past under the playhead. */
export function ReadSound({ audio: a, at }: { audio: AudioEvidence; at: number | null }) {
  const { t } = useTranslation();
  const aspect = (a.duration_s * a.spec_meta.px_per_s) / a.spec_meta.height_px, k = Math.min(1, (at ?? 0) / a.duration_s);
  const strip = `${aspect * 100}cqh`, head = `${k * aspect * 100}cqh`;
  const shift = `min(max(0px, ${head} - 40cqw), max(0px, ${strip} - 100cqw))`;
  return (
    <span className="absolute inset-0 block overflow-hidden" style={{ containerType: 'size' }}>
      <span className="absolute inset-y-0 left-0 block" style={{ width: strip, minWidth: '100cqw', transform: `translateX(calc(-1 * ${shift}))` }}>
        <img src={a.spectrogram_url} alt={t('spec.alt')} className="absolute inset-0 size-full" />
        {at !== null && <span className="absolute inset-y-0 w-0.5 bg-light" style={{ left: `${k * 100}%` }} />}
      </span>
      <span className="scan scan-cover scan-x" aria-hidden />
    </span>
  );
}
