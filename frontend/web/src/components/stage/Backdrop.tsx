import { useEffect, useRef } from 'react';
import { useLocation } from 'react-router';
import { reducedMotion } from '@/lib/hooks';
import type { Forest } from '@/three/forest';

/** Fixed hologram forest (a slowly circling, forested hill) behind every page: full strength on the overview hero, quieter elsewhere.
 *  Falls back to the flat page colour if WebGL is missing. */
export function Backdrop() {
  const ref = useRef<HTMLCanvasElement>(null);
  const f = useRef<Forest | null>(null);
  const intensity = useLocation().pathname === '/' ? 1 : 0.22;
  const want = useRef(intensity); want.current = intensity;
  useEffect(() => {
    let dead = false;
    void import('@/three/forest').then(({ Forest: F }) => {
      if (dead || !ref.current) return;
      try { f.current = new F(ref.current, { reduced: reducedMotion(), intensity: want.current }); } catch { /* flat background stays */ }
    });
    return () => { dead = true; f.current?.dispose(); f.current = null; };
  }, []);
  useEffect(() => { f.current?.setIntensity(intensity); }, [intensity]);
  return <canvas ref={ref} aria-hidden className="pointer-events-none fixed inset-0 -z-10 h-screen w-screen" />;
}
