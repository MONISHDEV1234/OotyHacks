import { useQuery } from '@tanstack/react-query';
import { useEffect, useState, useSyncExternalStore } from 'react';
import { api } from './api';
import type { ObservationSummary, Page } from './types';

export const useApi = <T,>(path: string, enabled = true) => useQuery({ queryKey: [path], queryFn: () => api.get<T>(path), enabled });

/** Every observation summary, page by page (the landing page and the overview share one cached copy). */
export function useAllObservations() {
  return useQuery({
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

export const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Counts up to `value` once (ease-out). Jumps straight there under reduced motion. */
export function useCountUp(value: number, ms = 1100) {
  const [shown, setShown] = useState(reducedMotion() ? value : 0);
  useEffect(() => {
    if (reducedMotion()) { setShown(value); return; }
    let raf = 0;
    const t0 = performance.now();
    const tick = (t: number) => {
      const k = Math.min(1, (t - t0) / ms);
      setShown(value * (1 - (1 - k) ** 3));
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, ms]);
  return shown;
}
