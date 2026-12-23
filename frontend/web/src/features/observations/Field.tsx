// Every observation as one dot. Changing the grouping moves each dot to its new place, so you can follow
// the same records from bucket to night to site. Hover inspects, click opens the evidence.
import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { BUCKET, BUCKETS, INK } from '@/lib/buckets';
import { count, date, siteName, time } from '@/lib/format';
import { reducedMotion } from '@/lib/hooks';
import type { Bucket, ObservationSummary, Site } from '@/lib/types';

type Mode = 'bucket' | 'night' | 'site';
const MODES: Mode[] = ['bucket', 'night', 'site'];
const STEP = 11, R = 3.8, GAP = 32, LABEL = 52, DUR = 750, SPREAD = 450;
const order = (b: Bucket) => BUCKETS.indexOf(b);
const ease = (k: number) => (k < 0.5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2);

const when = (key: string) => {
  const d = date(`${key}${'-01-01'.slice(key.length === 4 ? 0 : key.length === 7 ? 3 : 6)}T12:00:00+05:30`);
  return key.length === 4 ? key : key.length === 7 ? d.replace(/^\d+ /, '') : d.replace(/ \d{4}$/, '');
};

interface Layout { x: Float32Array; y: Float32Array; groups: { key: string; x: number; w: number; n: number }[]; rows: number }

const MOST = 14, OTHER = 'other';
/** One column per night while they fit, else per month, else per year; the busiest sites, and one column for the rest. */
function grouping(rows: ObservationSummary[], mode: Mode): (r: ObservationSummary) => string {
  if (mode === 'bucket') return (r) => r.bucket;
  if (mode === 'night') {
    const size = [10, 7, 4].find((n) => new Set(rows.map((r) => r.recorded_at.slice(0, n))).size <= MOST) ?? 4;
    return (r) => r.recorded_at.slice(0, size);
  }
  const n = new Map<string, number>();
  for (const r of rows) n.set(r.site_id, (n.get(r.site_id) ?? 0) + 1);
  if (n.size <= MOST) return (r) => r.site_id;
  const top = new Set([...n].sort((a, b) => b[1] - a[1]).slice(0, MOST - 1).map(([k]) => k));
  return (r) => (top.has(r.site_id) ? r.site_id : OTHER);
}

function layout(rows: ObservationSummary[], mode: Mode, W: number): Layout {
  const keyOf = grouping(rows, mode);
  const keys = mode === 'bucket' ? BUCKETS.filter((b) => rows.some((r) => r.bucket === b)) : [...new Set(rows.map(keyOf))].sort((a, b) => Number(a === OTHER) - Number(b === OTHER) || a.localeCompare(b));
  const gw = (W - GAP * (keys.length - 1)) / keys.length, cols = Math.max(1, Math.floor(gw / STEP));
  const x = new Float32Array(rows.length), y = new Float32Array(rows.length);
  let maxRows = 0;
  const groups = keys.map((key, g) => {
    const members = rows.map((r, i) => ({ r, i })).filter(({ r }) => keyOf(r) === key)
      .sort((a, b) => order(a.r.bucket) - order(b.r.bucket) || a.r.recorded_at.localeCompare(b.r.recorded_at));
    const gx = g * (gw + GAP);
    members.forEach(({ i }, k) => { x[i] = gx + (k % cols) * STEP + STEP / 2; y[i] = Math.floor(k / cols); });
    maxRows = Math.max(maxRows, Math.ceil(members.length / cols));
    return { key, x: gx, w: gw, n: members.length };
  });
  return { x, y, groups, rows: maxRows };
}

export function Field({ rows, sites }: { rows: ObservationSummary[]; sites: Site[] }) {
  const { t } = useTranslation();
  const nav = useNavigate();
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [W, setW] = useState(0);
  const [mode, setMode] = useState<Mode>('bucket');
  const [focus, setFocus] = useState<Bucket | null>(null);
  const [hover, setHover] = useState<number | null>(null);

  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setW(Math.floor(e!.contentRect.width)));
    ro.observe(wrap.current!);
    return () => ro.disconnect();
  }, []);

  const layouts = useMemo(() => (W ? Object.fromEntries(MODES.map((m) => [m, layout(rows, m, W)])) as Record<Mode, Layout> : null), [rows, W]);
  const plotH = layouts ? Math.max(...MODES.map((m) => layouts[m].rows)) * STEP + 8 : 0;
  const H = plotH + LABEL;
  const target = layouts?.[mode];

  // animation state lives outside React so the canvas can run at 60 fps
  const state = useRef({ fx: new Float32Array(0), fy: new Float32Array(0), cx: new Float32Array(0), cy: new Float32Array(0), a: new Float32Array(0), start: 0, raf: 0, first: true });
  const focusRef = useRef(focus); focusRef.current = focus;
  const hoverRef = useRef(hover); hoverRef.current = hover;

  useEffect(() => {
    if (!target) return;
    const s = state.current, n = rows.length, el = canvas.current!, ctx = el.getContext('2d')!;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    el.width = W * dpr; el.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const ty = (i: number) => plotH - target.y[i]! * STEP - STEP / 2;
    if (s.cx.length !== n) { s.cx = new Float32Array(n); s.cy = new Float32Array(n); s.a = new Float32Array(n).fill(0); s.first = true; }
    s.fx = s.cx.slice(); s.fy = s.cy.slice();
    if (s.first) for (let i = 0; i < n; i++) { s.fx[i] = target.x[i]!; s.fy[i] = plotH + 20; }
    s.start = performance.now() - (reducedMotion() ? 1e5 : 0);
    const intro = s.first;
    s.first = false;

    const frame = (now: number) => {
      let moving = false;
      ctx.clearRect(0, 0, W, H);
      const f = focusRef.current, hv = hoverRef.current;
      for (let i = 0; i < n; i++) {
        // stagger by destination so the change sweeps across the chart
        const delay = (target.x[i]! / W) * SPREAD + (intro ? (target.y[i]! / 40) * 300 : 0);
        const k = Math.min(1, Math.max(0, (now - s.start - delay) / DUR));
        if (k < 1) moving = true;
        const e = ease(k);
        s.cx[i] = s.fx[i]! + (target.x[i]! - s.fx[i]!) * e;
        s.cy[i] = s.fy[i]! + (ty(i) - s.fy[i]!) * e;
        const want = f && rows[i]!.bucket !== f ? 0.14 : 1;
        s.a[i]! += (want - s.a[i]!) * 0.18;
        if (Math.abs(want - s.a[i]!) > 0.01) moving = true;
        ctx.globalAlpha = s.a[i]! * (intro ? Math.min(1, k * 2) : 1);
        ctx.fillStyle = BUCKET[rows[i]!.bucket].light;
        ctx.beginPath(); ctx.arc(s.cx[i]!, s.cy[i]!, R, 0, Math.PI * 2); ctx.fill();
      }
      ctx.globalAlpha = 1;
      if (hv !== null && s.cx[hv] !== undefined) {
        ctx.strokeStyle = INK.ink1; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.arc(s.cx[hv]!, s.cy[hv]!, R + 3, 0, Math.PI * 2); ctx.stroke();
      }
      s.raf = moving ? requestAnimationFrame(frame) : 0;
    };
    cancelAnimationFrame(s.raf);
    s.raf = requestAnimationFrame(frame);
    const kick = () => { if (!s.raf) s.raf = requestAnimationFrame(frame); };
    (state.current as unknown as { kick: () => void }).kick = kick;
    return () => cancelAnimationFrame(s.raf);
  }, [target, rows, W, H, plotH]);

  useEffect(() => { (state.current as unknown as { kick?: () => void }).kick?.(); }, [focus, hover]);

  const pick = (e: React.PointerEvent) => {
    const b = canvas.current!.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top, s = state.current;
    let best = -1, bd = (STEP * 0.75) ** 2;
    for (let i = 0; i < s.cx.length; i++) { const d = (s.cx[i]! - x) ** 2 + (s.cy[i]! - y) ** 2; if (d < bd) { bd = d; best = i; } }
    setHover(best < 0 ? null : best);
  };

  const label = (key: string) => mode === 'bucket' ? t(BUCKET[key as Bucket].labelKey) : mode === 'night' ? when(key) : key === OTHER ? t('field.other') : sites.find((s) => s.id === key)?.name ?? key;
  const h = hover !== null ? rows[hover] : undefined;
  const s = state.current;

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-x-5 gap-y-1" onMouseLeave={() => setFocus(null)}>
          {BUCKETS.map((b) => (
            <button key={b} className={`flex items-center gap-2 py-1 transition-opacity duration-200 ${focus && focus !== b ? 'opacity-40' : ''}`}
              onMouseEnter={() => setFocus(b)} onFocus={() => setFocus(b)} onBlur={() => setFocus(null)} onClick={() => void nav(`/feed?bucket=${b}`, { viewTransition: true })}>
              <span className="size-2.5 rounded-full" style={{ background: BUCKET[b].light }} />
              <span>{t(BUCKET[b].labelKey)}</span>
              <span className="tabular-nums text-ink-2">{count(rows.filter((r) => r.bucket === b).length)}</span>
            </button>
          ))}
        </div>
        <div className="flex items-center gap-3">
          <span className="text-ink-2">{t('field.by')}</span>
          <div className="seg" role="group" aria-label={t('field.by')}>
            {MODES.map((m) => <button key={m} aria-pressed={mode === m} onClick={() => setMode(m)}>{t(`field.${m}`)}</button>)}
          </div>
        </div>
      </div>
      <div ref={wrap} className="relative" style={{ height: H || 260 }}>
        <canvas ref={canvas} className="absolute inset-0 cursor-pointer" style={{ width: W, height: H }} role="img"
          aria-label={t('field.aria', { n: rows.length })} onPointerMove={pick} onPointerLeave={() => setHover(null)}
          onClick={() => h && void nav(`/obs/${h.id}`, { viewTransition: true })} />
        {target?.groups.map((g, i) => (
          <div key={`${mode}-${g.key}`} className="rise pointer-events-none absolute border-t border-axis pt-2" style={{ left: g.x, width: g.w, top: plotH + 6, ['--i' as string]: i + 4 }}>
            <p className="truncate font-medium">{label(g.key)}</p>
            <p className="tabular-nums text-ink-2">{count(g.n)}</p>
          </div>
        ))}
        {h && hover !== null && (
          <div className="pointer-events-none absolute z-10 w-60 -translate-x-1/2 -translate-y-full rounded-xl border border-hairline bg-surface-1 px-3 py-2.5 shadow-[0_8px_24px_rgb(0_0_0/.45)]"
            style={{ left: Math.min(W - 120, Math.max(120, s.cx[hover]!)), top: s.cy[hover]! - 12 }}>
            <p className="flex items-center gap-1.5 font-medium"><span className="size-2 rounded-full" style={{ background: BUCKET[h.bucket].light }} />
              {h.bucket === 'known' && h.headline_species ? h.headline_species.common : t(`headline.${h.bucket}`)}</p>
            <p className="mt-0.5 font-mono text-[11px] text-ink-2">{h.id} · {siteName(h.site_id)} · {date(h.recorded_at)} {time(h.recorded_at)}</p>
          </div>
        )}
      </div>
    </div>
  );
}
