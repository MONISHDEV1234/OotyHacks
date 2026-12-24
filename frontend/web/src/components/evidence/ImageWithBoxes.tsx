import { RotateCcw, ZoomIn, ZoomOut } from 'lucide-react';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { pct } from '@/lib/format';
import type { ImageEvidence } from '@/lib/types';
import { Brackets } from './Scan';

/** Camera frame with the detector's boxes, zoom/pan and, when the model saved one, its attention map. */
export function ImageWithBoxes({ image, heatmap, highlight }: { image: ImageEvidence; heatmap: boolean; highlight?: number | null }) {
  const { t } = useTranslation();
  const [view, setView] = useState({ z: 1, x: 0, y: 0 });
  const drag = useRef<{ x: number; y: number } | null>(null);
  const zoom = (f: number) => setView((v) => { const z = Math.min(4, Math.max(1, v.z * f)); return z === 1 ? { z, x: 0, y: 0 } : { ...v, z }; });
  return (
    <div className="relative mx-auto overflow-hidden rounded-control bg-media" style={{ aspectRatio: `${image.width} / ${image.height}`, maxHeight: '60vh', maxWidth: `calc(60vh * ${image.width / image.height})` }}
      onPointerDown={(e) => { drag.current = { x: e.clientX - view.x, y: e.clientY - view.y }; e.currentTarget.setPointerCapture(e.pointerId); }}
      onPointerMove={(e) => { const d = drag.current; if (d && view.z > 1) setView((v) => ({ ...v, x: e.clientX - d.x, y: e.clientY - d.y })); }}
      onPointerUp={() => { drag.current = null; }}>
      <div className="absolute inset-0 transition-transform duration-200 ease-out" style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.z})` }}>
        <img src={image.url} alt={t('image.alt')} draggable={false} className="size-full" />
        {heatmap && image.heatmap_url && <img src={image.heatmap_url} alt="" className="absolute inset-0 size-full mix-blend-screen" />}
        <svg viewBox={`0 0 ${image.width} ${image.height}`} className="absolute inset-0 size-full" aria-hidden>
          {image.boxes.map((b, i) => <Brackets key={i} box={b} strong={highlight === i} />)}
        </svg>
        {image.boxes.map((b, i) => (
          // the tag keeps its size when the photo is zoomed, and moves inside the frame when there is no room above it
          <span key={i} className="rise after-read absolute origin-bottom-left" style={{ left: pct2(b.x / image.width), top: pct2(b.y / image.height) }}>
            <span className={`absolute left-0 block origin-bottom-left whitespace-nowrap rounded-md bg-plane/85 px-2 py-0.5 text-xs font-medium ${b.y / image.height < 0.08 ? 'top-1.5 ml-1.5' : 'bottom-1.5'}`} style={{ transform: `scale(${1 / view.z})` }}>
              {b.label} <span className="tabular-nums text-ink-2">{pct(b.score)}</span>
            </span>
          </span>
        ))}
        <span className="scan scan-y" aria-hidden />
      </div>
      <div className="absolute right-2 top-2 flex gap-1">
        <button className="btn !p-1.5" aria-label={t('image.zoomIn')} onClick={() => zoom(1.4)}><ZoomIn size={14} /></button>
        <button className="btn !p-1.5" aria-label={t('image.zoomOut')} onClick={() => zoom(1 / 1.4)}><ZoomOut size={14} /></button>
        <button className="btn !p-1.5" aria-label={t('image.reset')} onClick={() => setView({ z: 1, x: 0, y: 0 })}><RotateCcw size={14} /></button>
      </div>
    </div>
  );
}

const pct2 = (v: number) => `${(v * 100).toFixed(2)}%`;
