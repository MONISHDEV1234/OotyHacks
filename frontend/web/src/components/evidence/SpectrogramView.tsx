import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { freqToY } from '@/lib/mel';
import type { Region, SpecMeta } from '@/lib/types';

const TICKS = [500, 1000, 2000, 4000, 8000, 16000];

/** Spectrogram image with SVG regions positioned by the formula in doc 04 §4. */
export function SpectrogramView({ src, meta, duration, regions, playhead, attributionSrc, highlight, onSeek }: {
  src: string; meta: SpecMeta; duration: number; regions: Region[]; playhead?: number;
  attributionSrc?: string; highlight?: number | null; onSeek?: (t: number) => void;
}) {
  const { t } = useTranslation();
  const [ready, setReady] = useState<string>();
  const W = duration * meta.px_per_s, H = meta.height_px;
  return (
    <div className="flex gap-2">
      <div className="relative w-9 shrink-0 font-mono text-[10px] text-ink-2" aria-hidden>
        {TICKS.map((f) => <span key={f} className="absolute right-0 -translate-y-1/2" style={{ top: `${(freqToY(f, meta) / H) * 100}%` }}>{f / 1000}k</span>)}
      </div>
      <div className="min-w-0 flex-1">
        <div className="relative overflow-hidden rounded-control bg-media" style={{ aspectRatio: `${W} / ${H}` }}>
          {ready !== src && <div className="absolute inset-0 animate-pulse bg-surface-1" />}
          <img key={src} src={src} alt={t('spec.alt')} onLoad={() => setReady(src)} className={`absolute inset-0 size-full ${ready === src ? 'print-in' : 'opacity-0'}`} />
          {attributionSrc && <img src={attributionSrc} alt={t('spec.attribution')} className="absolute inset-0 size-full mix-blend-screen" />}
          <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="absolute inset-0 size-full cursor-crosshair"
            onClick={(e) => { const b = e.currentTarget.getBoundingClientRect(); onSeek?.(((e.clientX - b.left) / b.width) * duration); }}>
            {regions.map((r, i) => (
              <rect key={`${src}-${i}`} x={r.t0 * meta.px_per_s} y={freqToY(r.f1, meta)} width={(r.t1 - r.t0) * meta.px_per_s}
                height={freqToY(r.f0, meta) - freqToY(r.f1, meta)} fill={highlight === i ? 'rgb(255 255 255 / .18)' : 'none'}
                stroke="var(--color-light)" strokeWidth={highlight === i ? 3 : 1.5} vectorEffect="non-scaling-stroke"
                style={{ animation: `fade-in .35s ease-out ${0.7 + i * 0.18}s both` }}>
                <title>{r.label} · {r.score.toFixed(2)}</title>
              </rect>
            ))}
            {playhead !== undefined && <line x1={playhead * meta.px_per_s} x2={playhead * meta.px_per_s} y1={0} y2={H} stroke="var(--color-light)" strokeWidth={2} vectorEffect="non-scaling-stroke" />}
          </svg>
        </div>
        <div className="mt-1 flex justify-between font-mono text-[10px] text-ink-2">
          {Array.from({ length: 6 }, (_, i) => <span key={i}>{((i * duration) / 5).toFixed(duration > 20 ? 0 : 1)}s</span>)}
        </div>
      </div>
    </div>
  );
}
