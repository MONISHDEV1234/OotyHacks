// One small picture per page group on the landing page. Each is drawn from the same data as the pages behind it.
import { useEffect, useMemo, useRef, type ComponentType, type CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import { BUCKET, BUCKETS, INK } from '@/lib/buckets';
import { metres } from '@/lib/format';
import { reducedMotion, useAllObservations, useApi } from '@/lib/hooks';
import type { MapPoints, Metrics, Trends } from '@/lib/types';

interface Dot { x: number; y: number; r: number; color: string; a: number; wait: number }

/** Dots that settle into place once, then stay still. `place` lays them out for the size of the box. */
function Dots({ place, label }: { place: (w: number, h: number) => Dot[]; label: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = ref.current!, ctx = el.getContext('2d')!;
    let raf = 0;
    const born = performance.now() - (reducedMotion() ? 1e5 : 0);
    const start = () => {
      const w = el.clientWidth, h = el.clientHeight, dpr = Math.min(2, window.devicePixelRatio || 1), dots = place(w, h);
      el.width = w * dpr; el.height = h * dpr;
      const draw = (now: number) => {
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, w, h);
        let moving = false;
        for (const d of dots) {
          const k = Math.min(1, Math.max(0, (now - born - d.wait) / 700)), e = 1 - (1 - k) ** 3;
          if (k < 1) moving = true;
          ctx.globalAlpha = d.a * e; ctx.fillStyle = d.color;
          ctx.beginPath(); ctx.arc(d.x, d.y + (1 - e) * 14, d.r, 0, 6.3); ctx.fill();
        }
        raf = moving ? requestAnimationFrame(draw) : 0;
      };
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(draw);
    };
    const ro = new ResizeObserver(start);
    ro.observe(el);
    return () => { ro.disconnect(); cancelAnimationFrame(raf); };
  }, [place]);
  return <canvas ref={ref} role="img" aria-label={label} className="absolute inset-0 size-full" />;
}

/** Recordings: every observation as a dot, one column per slice of time, stacked by answer. */
function Recordings() {
  const { t } = useTranslation();
  const rows = useAllObservations().data;
  const place = useMemo(() => (w: number, h: number): Dot[] => {
    if (!rows?.length) return [];
    const at = rows.map((r) => Date.parse(r.recorded_at)), lo = Math.min(...at), hi = Math.max(...at);
    const step = Math.max(6, Math.min(11, Math.sqrt((w * h * 0.42) / rows.length))), cols = Math.floor((w - 48) / step), stacks: number[][] = Array.from({ length: cols }, () => []);
    rows.forEach((r, i) => stacks[Math.min(cols - 1, Math.floor(((at[i]! - lo) / Math.max(1, hi - lo)) * cols))]!.push(BUCKETS.indexOf(r.bucket)));
    const tall = Math.max(...stacks.map((s) => s.length)), dy = Math.min(step, (h - 44) / tall);
    return stacks.flatMap((s, c) => s.sort((a, b) => a - b).map((b, k): Dot => ({ x: 24 + (c + 0.5) * ((w - 48) / cols), y: h - 22 - (k + 0.5) * dy, r: Math.min(step, dy) * 0.36, color: BUCKET[BUCKETS[b]!].light, a: 0.95, wait: c * 9 + k * 12 })));
  }, [rows]);
  return <Dots place={place} label={t('nav.observations')} />;
}

/** Discovery: the real map of signals, with the unfamiliar groups lit. */
function Discovery() {
  const { t } = useTranslation();
  const m = useApi<MapPoints>('/map').data;
  const place = useMemo(() => (w: number, h: number): Dot[] => {
    if (!m) return [];
    const near = m.id.map((_, i) => i).filter((i) => m.bucket[i] !== 'noise'), step = Math.max(1, Math.floor(near.length / 2600));
    const shown = near.filter((i, k) => m.cluster[i] || k % step === 0), xs = shown.map((i) => m.x[i]!), ys = shown.map((i) => m.y[i]!);
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    return shown.map((i): Dot => {
      const lit = !!m.cluster[i] && m.bucket[i] === 'unfamiliar', x = (m.x[i]! - x0) / (x1 - x0 || 1), y = (m.y[i]! - y0) / (y1 - y0 || 1);
      return { x: 30 + x * (w - 60), y: h - 20 - y * (h - 40), r: lit ? 2.4 : 1.5, color: lit ? BUCKET.unfamiliar.light : INK.ink3, a: lit ? 0.95 : 0.42, wait: lit ? 500 + x * 500 : x * 400 };
    }).sort((a, b) => a.a - b.a);
  }, [m]);
  return <Dots place={place} label={t('nav.discover')} />;
}

/** Ecology: how many species were found at each height, drawn as the ridge it resembles. */
function Ecology() {
  const { t } = useTranslation();
  const rows = useApi<Trends>('/trends').data?.richness_by_elev;
  if (!rows || rows.length < 2) return null;
  const pts = [...rows].sort((a, b) => a.elev_m - b.elev_m), lo = pts[0]!.elev_m, hi = pts.at(-1)!.elev_m, top = Math.max(...pts.map((p) => p.species));
  const xy = pts.map((p) => [((p.elev_m - lo) / (hi - lo || 1)) * 600, 170 - (p.species / top) * 128] as const);
  const d = xy.map(([x, y], i) => { const q = xy[i - 1]; return q ? `C${(q[0] + x) / 2} ${q[1]} ${(q[0] + x) / 2} ${y} ${x} ${y}` : `M${x} ${y}`; }).join('');
  return (
    <>
      <svg viewBox="0 0 600 208" preserveAspectRatio="none" className="absolute inset-0 size-full" role="img" aria-label={t('eco.elev')}>
        <defs><linearGradient id="ridge" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="var(--color-brand-700)" stopOpacity=".34" /><stop offset="1" stopColor="var(--color-brand-700)" stopOpacity="0" /></linearGradient></defs>
        <path d={`${d}V208H0Z`} fill="url(#ridge)" style={{ animation: 'fade-in .9s ease-out .5s both' }} />
        <path d={d} fill="none" stroke="var(--color-brand-700)" strokeWidth={2} vectorEffect="non-scaling-stroke" pathLength={1} strokeDasharray={1} strokeDashoffset={1} style={{ animation: 'draw 1.4s ease-out .1s forwards' }} />
      </svg>
      <p className="absolute inset-x-6 bottom-3 flex justify-between text-xs tabular-nums text-ink-2"><span>{metres(lo)}</span><span>{metres(hi)}</span></p>
    </>
  );
}

/** Evidence: how strange each test item looked to the models, known species against ones hidden from training. */
function Evidence() {
  const { t } = useTranslation();
  const m = useApi<Metrics>('/metrics').data;
  if (!m) return null;
  const bars = 44, bins = Array.from({ length: bars }, () => [0, 0] as [number, number]);
  for (const x of m.item_scores) if (!x.is_noise) bins[Math.min(bars - 1, Math.floor(x.novelty * bars))]![x.is_unknown ? 1 : 0]++;
  const most = Math.max(...bins.map(([a, b]) => a + b), 1);
  return (
    <div className="absolute inset-x-6 bottom-9 top-6" role="img" aria-label={t('trust.threshold')}>
      <div className="flex h-full items-end gap-[3px]">
        {bins.map(([a, b], i) => (
          <span key={i} className="stem flex h-full flex-1 origin-bottom flex-col justify-end gap-px" style={{ '--i': i } as CSSProperties}>
            {b > 0 && <span className="rounded-t-[2px]" style={{ height: `${(b / most) * 100}%`, background: BUCKET.unfamiliar.light }} />}
            {a > 0 && <span className={b ? '' : 'rounded-t-[2px]'} style={{ height: `${(a / most) * 100}%`, background: BUCKET.known.light }} />}
          </span>
        ))}
      </div>
      <span className="absolute inset-y-0 w-px bg-ink-1/70" style={{ left: `${m.thresholds.tau_novel * 100}%` }} />
      <p className="absolute inset-x-0 -bottom-6 flex justify-between text-xs text-ink-2"><span>{t('trust.trulyKnown')}</span><span>{t('trust.trulyUnknown')}</span></p>
    </div>
  );
}

export const PREVIEWS: Record<string, ComponentType> = { see: Recordings, find: Discovery, read: Ecology, check: Evidence };
