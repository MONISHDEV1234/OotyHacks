import { useEffect, useRef } from 'react';
import { reducedMotion } from '@/lib/hooks';

/** Fixed night-forest scene behind every page. Falls back to the flat page colour if WebGL is missing. */
export function Backdrop() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    let dead = false, f: { dispose: () => void } | undefined;
    void import('@/three/forest').then(({ Forest }) => {
      if (dead || !ref.current) return;
      try { f = new Forest(ref.current, { reduced: reducedMotion() }); } catch { /* flat background stays */ }
    });
    return () => { dead = true; f?.dispose(); };
  }, []);
  return <canvas ref={ref} aria-hidden className="pointer-events-none fixed inset-0 -z-10 h-screen w-screen" />;
}
