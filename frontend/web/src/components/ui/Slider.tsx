import type { CSSProperties } from 'react';

interface Props { value: number; min?: number; max?: number; step?: number; onChange: (v: number) => void; label: string; disabled?: boolean; className?: string }

/** A range input whose track fills up to the thumb. */
export function Slider({ value, min = 0, max = 1, step = 0.01, onChange, label, disabled, className = 'w-full' }: Props) {
  return (
    <input type="range" className={`slider ${className}`} style={{ '--v': (value - min) / (max - min) } as CSSProperties} min={min} max={max} step={step} value={value}
      disabled={disabled} aria-label={label} onChange={(e) => onChange(Number(e.target.value))} />
  );
}

/** Two thumbs on one track, for a from-to range. */
export function RangeSlider({ value: [from, to], min, max, step = 1, onChange, labels, className = 'w-40' }: {
  value: [number, number]; min: number; max: number; step?: number; onChange: (v: [number, number]) => void; labels: [string, string]; className?: string;
}) {
  const at = (v: number) => `${((v - min) / (max - min)) * 100}%`;
  return (
    <span className={`slider-pair relative inline-block h-5 ${className}`}>
      <span className="absolute inset-x-0 top-2 h-1 rounded-full bg-surface-3" aria-hidden><span className="absolute h-full rounded-full bg-brand-700" style={{ left: at(from), right: `calc(100% - ${at(to)})` }} /></span>
      <input type="range" className="slider" min={min} max={max} step={step} value={from} aria-label={labels[0]} onChange={(e) => onChange([Math.min(Number(e.target.value), to), to])} />
      <input type="range" className="slider" min={min} max={max} step={step} value={to} aria-label={labels[1]} onChange={(e) => onChange([from, Math.max(Number(e.target.value), from)])} />
    </span>
  );
}
