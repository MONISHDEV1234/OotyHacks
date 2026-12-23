import { RotateCcw, ZoomIn, ZoomOut } from 'lucide-react';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { ImageEvidence } from '@/lib/types';

/** Camera frame with pixel boxes, zoom/pan and an optional attribution overlay. */
export function ImageWithBoxes({ image, heatmap, highlight }: { image: ImageEvidence; heatmap: boolean; highlight?: number | null }) {
  const { t } = useTranslation();
  const [view, setView] = useState({ z: 1, x: 0, y: 0 });
  const drag = useRef<{ x: number; y: number } | null>(null);
  const zoom = (f: number) => setView((v) => { const z = Math.min(4, Math.max(1, v.z * f)); return z === 1 ? { z, x: 0, y: 0 } : { ...v, z }; });
  return (
    <div className="relative overflow-hidden rounded-control bg-media" style={{ aspectRatio: `${image.width} / ${image.height}`, maxHeight: '60vh' }}
      onPointerDown={(e) => { drag.current = { x: e.clientX - view.x, y: e.clientY - view.y }; e.currentTarget.setPointerCapture(e.pointerId); }}
      onPointerMove={(e) => { const d = drag.current; if (d && view.z > 1) setView((v) => ({ ...v, x: e.clientX - d.x, y: e.clientY - d.y })); }}
      onPointerUp={() => { drag.current = null; }}>
      <div className="absolute inset-0 transition-transform duration-200 ease-out" style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.z})` }}>
        <img src={image.url} alt={t('image.alt')} draggable={false} className="size-full" />
        <svg viewBox={`0 0 ${image.width} ${image.height}`} className="absolute inset-0 size-full">
          {heatmap && image.boxes.map((b, i) => (
            <ellipse key={i} cx={b.x + b.w / 2} cy={b.y + b.h / 2} rx={b.w / 1.8} ry={b.h / 1.8} fill="var(--color-light)" opacity=".28" style={{ filter: 'blur(40px)' }} />
          ))}
          {image.boxes.map((b, i) => (
            <g key={i}>
              <rect x={b.x} y={b.y} width={b.w} height={b.h} fill="none" stroke="var(--color-light)" strokeWidth={highlight === i ? 8 : 4}
                pathLength={1} strokeDasharray={1} strokeDashoffset={1} style={{ animation: 'draw .9s ease-out .3s forwards' }} />
              <rect x={b.x} y={b.y - 40} width={230} height={40} fill="var(--color-light)" />
              <text x={b.x + 12} y={b.y - 11} fontSize="28" fill="var(--color-media)">{b.label} {b.score.toFixed(2)}</text>
            </g>
          ))}
        </svg>
      </div>
      <div className="absolute right-2 top-2 flex gap-1">
        <button className="btn !p-1.5" aria-label={t('image.zoomIn')} onClick={() => zoom(1.4)}><ZoomIn size={14} /></button>
        <button className="btn !p-1.5" aria-label={t('image.zoomOut')} onClick={() => zoom(1 / 1.4)}><ZoomOut size={14} /></button>
        <button className="btn !p-1.5" aria-label={t('image.reset')} onClick={() => setView({ z: 1, x: 0, y: 0 })}><RotateCcw size={14} /></button>
      </div>
    </div>
  );
}
