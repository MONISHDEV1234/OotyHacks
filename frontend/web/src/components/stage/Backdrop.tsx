import { useEffect, useRef } from 'react';
import { useLocation } from 'react-router';
import { reducedMotion } from '@/lib/hooks';
import type { Forest } from '@/three/forest';

/** The hologram forest: the whole first screen on the landing page, and a misty band behind the title of every other page.
 *  It scrolls away with the page, so content always sits on the calm page colour. Without WebGL that colour simply stays. */
export function Backdrop() {
  const ref = useRef<HTMLCanvasElement>(null);
  const f = useRef<Forest | null>(null);
  const home = useLocation().pathname === '/';
  const quiet = useRef(!home); quiet.current = !home;
  useEffect(() => {
    let dead = false;
    void import('@/three/forest').then(({ Forest: F }) => {
      if (dead || !ref.current) return;
      try { f.current = new F(ref.current, { reduced: reducedMotion(), quiet: quiet.current }); } catch { /* flat background stays */ }
    });
    return () => { dead = true; f.current?.dispose(); f.current = null; };
  }, []);
  useEffect(() => { f.current?.setQuiet(!home); }, [home]);
  const veil = 'absolute inset-0 transition-opacity duration-700 ease-out';
  return (
    <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-screen overflow-hidden">
      <canvas ref={ref} className="size-full" />
      {/* landing page: dark towards the headline; other pages: gone within the title band */}
      <div className={`${veil} bg-[linear-gradient(to_top,var(--color-plane)_2%,color-mix(in_oklab,var(--color-plane)_64%,transparent)_30%,transparent_58%)] ${home ? '' : 'opacity-0'}`} />
      <div className={`${veil} bg-[linear-gradient(to_bottom,transparent_0,color-mix(in_oklab,var(--color-plane)_55%,transparent)_190px,var(--color-plane)_400px),linear-gradient(to_right,var(--color-plane)_8%,color-mix(in_oklab,var(--color-plane)_70%,transparent)_48%,transparent_78%)] ${home ? 'opacity-0' : ''}`} />
    </div>
  );
}
