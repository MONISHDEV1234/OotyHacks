// Every observation as one dot. Changing the grouping moves each dot to its new place, so you can follow
// the same records from bucket to night to site. Hover inspects, click opens the evidence.
import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { Card } from '@/components/ui/layout';
import { BUCKET, BUCKETS, INK } from '@/lib/buckets';
import { count, date, pct, siteName, time } from '@/lib/format';
import { reducedMotion } from '@/lib/hooks';
import type { Bucket, ObservationSummary, Site } from '@/lib/types';

type Mode = 'bucket' | 'night' | 'site';
const MODES: Mode[] = ['bucket', 'night', 'site'];
const GAP = 22, LABEL = 100, DUR = 750, SPREAD = 450;
/** Dots are as large as the tallest block allows, so a few records fill the panel and many thousand still fit in it. */
const STEPS = [20, 19, 18, 17, 16, 15, 14, 13, 12, 11, 10, 9, 8, 7, 6], TALL = 270;
/** Room a block needs for the name under it, in pixels. */
const NAME: Record<Mode, number> = { bucket: 166, night: 60, site: 88 };
const order = (b: Bucket) => BUCKETS.indexOf(b);
const ease = (k: number) => (k < 0.5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2);

const when = (key: string) => {
  if (key.includes('–')) return key;
  const d = date(`${key}${'-01-01'.slice(key.length === 4 ? 0 : key.length === 7 ? 3 : 6)}T12:00:00+05:30`);
  return key.length === 4 ? key : key.length === 7 ? d.replace(/^\d+ /, '') : d.replace(/ \d{4}$/, '');
};

interface Layout { x: Float32Array; y: Float32Array; groups: { key: string; x: number; w: number; n: number }[]; rows: number; step: number }

const OTHER = 'other';
/** One block per night while they fit, else per month, per year, or per few years; the busiest sites, and one block for the rest. */
function grouping(rows: ObservationSummary[], mode: Mode, most: number): (r: ObservationSummary) => string {
  if (mode === 'bucket') return (r) => r.bucket;
  if (mode === 'night') {
    const size = [10, 7, 4].find((n) => new Set(rows.map((r) => r.recorded_at.slice(0, n))).size <= most);
    if (size) return (r) => r.recorded_at.slice(0, size);
    const years = rows.map((r) => Number(r.recorded_at.slice(0, 4))), first = Math.min(...years), last = Math.max(...years), span = Math.ceil((last - first + 1) / most);
    return (r) => { const a = first + Math.floor((Number(r.recorded_at.slice(0, 4)) - first) / span) * span; return `${a}–${String(Math.min(last, a + span - 1)).slice(2)}`; };
  }
  const n = new Map<string, number>();
  for (const r of rows) n.set(r.site_id, (n.get(r.site_id) ?? 0) + 1);
  if (n.size <= most) return (r) => r.site_id;
  const top = new Set([...n].sort((a, b) => b[1] - a[1]).slice(0, most - 1).map(([k]) => k));
  return (r) => (top.has(r.site_id) ? r.site_id : OTHER);
}

/** Blocks side by side. Each gets the width its name needs; the rest of the width goes to the tallest block, again and again,
 *  so all end up about equally high: a block that holds more records is wider, not taller. */
function layout(rows: ObservationSummary[], mode: Mode, W: number, step: number, most: number): Layout {
  const gap = W < 640 ? 14 : GAP;
  const keyOf = grouping(rows, mode, Math.min(most, Math.max(3, Math.floor((W + gap) / (NAME[mode] + gap)))));
  const keys = mode === 'bucket' ? BUCKETS.filter((b) => rows.some((r) => r.bucket === b)) : [...new Set(rows.map(keyOf))].sort((a, b) => Number(a === OTHER) - Number(b === OTHER) || a.localeCompare(b));
  const members = new Map<string, { r: ObservationSummary; i: number }[]>(keys.map((k) => [k, []]));
  rows.forEach((r, i) => members.get(keyOf(r))!.push({ r, i }));
  const free = Math.floor((W - gap * (keys.length - 1)) / step), least = Math.max(1, Math.min(Math.ceil(NAME[mode] / step), Math.floor(free / keys.length)));
  const blocks = keys.map((key) => ({ key, of: members.get(key)!, cols: least })), high = (b: (typeof blocks)[number]) => Math.ceil(b.of.length / b.cols);
  for (let left = free - least * keys.length; left > 0; left--) {
    const tallest = blocks.reduce((a, b) => (high(b) > high(a) ? b : a));
    if (high(tallest) <= 1) break;
    tallest.cols++;
  }
  const x = new Float32Array(rows.length), y = new Float32Array(rows.length);
  let at = 0;
  const groups = blocks.map((b) => {
    b.of.sort((p, q) => order(p.r.bucket) - order(q.r.bucket) || p.r.recorded_at.localeCompare(q.r.recorded_at))
      .forEach(({ i }, k) => { x[i] = at + (k % b.cols) * step + step / 2; y[i] = Math.floor(k / b.cols); });
    const g = { key: b.key, x: at, w: b.cols * step, n: b.of.length };
    at += g.w + gap;
    return g;
  });
  return { x, y, groups, step, rows: Math.max(...blocks.map(high)) };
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

  // for each grouping, the most groups and the largest dots that fit the panel; the dots change size on the way
  const layouts = useMemo(() => {
    if (!W) return null;
    const best = (mode: Mode) => {
      for (const most of [14, 10, 7, 5]) for (const step of STEPS) { const l = layout(rows, mode, W, step, most); if (l.rows * step <= TALL) return l; }
      return layout(rows, mode, W, STEPS.at(-1)!, 5);
    };
    return Object.fromEntries(MODES.map((m) => [m, best(m)])) as Record<Mode, Layout>;
  }, [rows, W]);
  const plotH = layouts ? Math.max(...MODES.map((m) => layouts[m].rows * layouts[m].step)) + 8 : 0;
  const H = plotH + LABEL;
  const target = layouts?.[mode];

  // animation state lives outside React so the canvas can run at 60 fps
  const state = useRef({ fx: new Float32Array(0), fy: new Float32Array(0), cx: new Float32Array(0), cy: new Float32Array(0), a: new Float32Array(0), r: 0, start: 0, raf: 0, first: true });
  const focusRef = useRef(focus); focusRef.current = focus;
  const hoverRef = useRef(hover); hoverRef.current = hover;

  useEffect(() => {
    if (!target) return;
    const s = state.current, n = rows.length, el = canvas.current!, ctx = el.getContext('2d')!;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    el.width = W * dpr; el.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const { step } = target, R = step * 0.35, R0 = s.first || !s.r ? R : s.r;
    const ty = (i: number) => plotH - target.y[i]! * step - step / 2;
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
        ctx.beginPath(); ctx.arc(s.cx[i]!, s.cy[i]!, R0 + (R - R0) * e, 0, Math.PI * 2); ctx.fill();
      }
      s.r = R;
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
    let best = -1, bd = ((target?.step ?? 10) * 0.75) ** 2;
    for (let i = 0; i < s.cx.length; i++) { const d = (s.cx[i]! - x) ** 2 + (s.cy[i]! - y) ** 2; if (d < bd) { bd = d; best = i; } }
    setHover(best < 0 ? null : best);
  };

  const label = (key: string) => mode === 'bucket' ? t(BUCKET[key as Bucket].labelKey) : mode === 'night' ? when(key) : key === OTHER ? t('field.other') : sites.find((s) => s.id === key)?.name ?? key;
  const h = hover !== null ? rows[hover] : undefined;
  const s = state.current;

  const total = Math.max(1, rows.length);
  return (
    <Card title={t('field.title')} sub={t('field.sub')} i={2} aside={
      <div className="flex max-w-full items-center gap-3">
        <span className="text-ink-2 max-sm:hidden">{t('field.by')}</span>
        <div className="seg" role="group" aria-label={t('field.by')}>
          {MODES.map((m) => <button key={m} aria-pressed={mode === m} onClick={() => setMode(m)}>{t(`field.${m}`)}</button>)}
        </div>
      </div>}>
      <div ref={wrap} className="relative" style={{ height: H || 260 }}>
        <canvas ref={canvas} className="absolute inset-0 cursor-pointer" style={{ width: W, height: H }} role="img"
          aria-label={t('field.aria', { n: rows.length })} onPointerMove={pick} onPointerLeave={() => setHover(null)}
          onClick={() => h && void nav(`/obs/${h.id}`, { viewTransition: true })} />
        {target?.groups.map((g, i) => {
          const cls = 'rise absolute border-t border-axis pt-3 text-left', at = { left: g.x, width: g.w, top: plotH + 6, ['--i' as string]: i + 4 };
          const n = <span className="block text-[clamp(1.125rem,1.9vw,1.625rem)] font-semibold leading-none tracking-[-0.03em]">{count(g.n)}</span>;
          if (mode !== 'bucket') return <p key={`${mode}-${g.key}`} className={`${cls} pointer-events-none`} style={at}><span className="mb-1.5 line-clamp-2 min-h-[2.4em] text-[13px] leading-[1.2] text-ink-2">{label(g.key)}</span>{n}</p>;
          const b = g.key as Bucket;
          return (
            <button key={g.key} className={`${cls} transition-opacity duration-200 ${focus && focus !== b ? 'opacity-40' : ''}`} style={at}
              onMouseEnter={() => setFocus(b)} onMouseLeave={() => setFocus(null)} onFocus={() => setFocus(b)} onBlur={() => setFocus(null)} onClick={() => void nav(`/feed?bucket=${b}`, { viewTransition: true })}>
              <span className="mb-2 flex items-center gap-2 leading-tight text-ink-2 max-sm:text-xs"><span className="size-2.5 shrink-0 rounded-full max-sm:hidden" style={{ background: BUCKET[b].light }} />{label(b)}</span>
              <span className="flex items-baseline gap-2">{n}<span className="text-ink-3 max-sm:hidden">{pct(g.n / total)}</span></span>
            </button>
          );
        })}
        {h && hover !== null && (
          <div className="pop pointer-events-none absolute z-10 w-64 -translate-x-1/2 -translate-y-full px-3.5 py-3"
            style={{ left: Math.min(W - 128, Math.max(128, s.cx[hover]!)), top: s.cy[hover]! - 14 }}>
            <p className="flex items-center gap-2 font-medium"><span className="size-2.5 rounded-full" style={{ background: BUCKET[h.bucket].light }} />
              {h.bucket === 'known' && h.headline_species ? h.headline_species.common : t(`headline.${h.bucket}`)}</p>
            <p className="mt-1 text-[13px] text-ink-2">{siteName(h.site_id)} · {date(h.recorded_at)}, {time(h.recorded_at)}</p>
          </div>
        )}
      </div>
      {mode !== 'bucket' && (
        <ul className="rise mt-1 flex flex-wrap gap-x-6 gap-y-1 text-ink-2" onMouseLeave={() => setFocus(null)}>
          {BUCKETS.map((b) => (
            <li key={b} onMouseEnter={() => setFocus(b)} className={`flex items-center gap-2 transition-opacity duration-200 ${focus && focus !== b ? 'opacity-40' : ''}`}><span className="size-2.5 rounded-full" style={{ background: BUCKET[b].light }} />{t(BUCKET[b].labelKey)}</li>
          ))}
        </ul>
      )}
    </Card>
  );
}
