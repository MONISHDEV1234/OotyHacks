import { useQuery } from '@tanstack/react-query';
import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type RefCallback, type RefObject } from 'react';
import { api } from './api';
import type { ObservationSummary, Page } from './types';

export const useApi = <T,>(path: string, enabled = true) => useQuery({ queryKey: [path], queryFn: () => api.get<T>(path), enabled });

/** Every observation summary, page by page (the landing page and the overview share one cached copy). */
export function useAllObservations(enabled = true) {
  return useQuery({
    enabled,
    queryKey: ['all-observations'],
    queryFn: async () => {
      const out: ObservationSummary[] = [];
      for (let cursor: string | null = ''; cursor !== null;) {
        const page: Page<ObservationSummary> = await api.get(`/observations?limit=200${cursor && `&cursor=${cursor}`}`);
        out.push(...page.items);
        cursor = page.next_cursor;
      }
      return out;
    },
  });
}

const watchNetwork = (changed: () => void) => {
  window.addEventListener('online', changed);
  window.addEventListener('offline', changed);
  return () => { window.removeEventListener('online', changed); window.removeEventListener('offline', changed); };
};
/** Does this laptop have a network? The app works either way: this only drives the "Offline" badge. */
export const useOnline = () => useSyncExternalStore(watchNetwork, () => navigator.onLine);

const watchScroll = (changed: () => void) => { window.addEventListener('scroll', changed, { passive: true }); return () => window.removeEventListener('scroll', changed); };
/** Has the page moved more than `px` from its top? The header is see-through until then. */
export const useScrolled = (px = 12) => useSyncExternalStore(watchScroll, () => window.scrollY > px);

export const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
export const EASE = 'cubic-bezier(.2,.7,.2,1)';

/** Turns true once the element has been on screen, or `share` of it (0-1) for motion that must not start early. Put `data-wait={!seen || undefined}` on it and its entrance motion waits for that. */
export function useSeen<T extends Element>(share = 0): [RefCallback<T>, boolean] {
  const [el, ref] = useState<T | null>(null); // state, not a ref object: the element may appear long after the component does
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    if (!el || seen) return;
    const io = new IntersectionObserver(([e]) => { if (e?.isIntersecting) { setSeen(true); io.disconnect(); } }, share ? { threshold: share } : { rootMargin: '0px 0px -8% 0px' });
    io.observe(el);
    return () => io.disconnect();
  }, [el, seen, share]);
  return [ref, seen];
}

/** Children marked `data-flip="key"` glide to their new place when their order changes, instead of jumping. */
export function useFlip<T extends HTMLElement>(order: string): RefObject<T | null> {
  const ref = useRef<T>(null);
  const was = useRef(new Map<string, { x: number; y: number }>());
  useLayoutEffect(() => {
    const now = new Map<string, { x: number; y: number }>();
    for (const el of ref.current?.querySelectorAll<HTMLElement>('[data-flip]') ?? []) {
      const key = el.dataset.flip!, to = { x: el.offsetLeft, y: el.offsetTop }, from = was.current.get(key);
      now.set(key, to);
      if (from && (from.x !== to.x || from.y !== to.y) && !reducedMotion()) {
        el.animate([{ transform: `translate(${from.x - to.x}px, ${from.y - to.y}px)` }, { transform: 'none' }], { duration: 550, easing: EASE });
      }
    }
    was.current = now;
  }, [order]);
  return ref;
}

/** Counts up to `value` once (ease-out). Jumps straight there under reduced motion. */
export function useCountUp(value: number, ms = 1100, run = true) {
  const [shown, setShown] = useState(reducedMotion() ? value : 0);
  useEffect(() => {
    if (reducedMotion()) { setShown(value); return; }
    if (!run) return;
    let raf = 0;
    const t0 = performance.now();
    const tick = (t: number) => {
      const k = Math.min(1, (t - t0) / ms);
      setShown(value * (1 - (1 - k) ** 3));
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, ms, run]);
  return shown;
}
