// React shell for the 3D stage. three.js loads only when a stage is on screen.
import { type ReactNode, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { usePlayer } from '@/lib/player';
import { reducedMotion } from '@/lib/hooks';
import type { Bucket, Species, TaxonomyPlacement } from '@/lib/types';
import { BUCKET } from '@/lib/buckets';
import { subjectFor, type Subject } from '@/three/bodyplan';
import type { AnimalStage as Engine } from '@/three/stage';

export function AnimalStage({ subject, urls, className = '', children }: { subject: Subject | null; urls?: string[]; className?: string; children?: ReactNode }) {
  const { t } = useTranslation();
  const ref = useRef<HTMLCanvasElement>(null);
  const engine = useRef<Engine | null>(null);
  const urlsRef = useRef(urls); urlsRef.current = urls;
  const subRef = useRef(subject); subRef.current = subject;
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let dead = false;
    void import('@/three/stage').then(({ AnimalStage: E }) => {
      if (dead || !ref.current) return;
      try {
        engine.current = new E(ref.current, {
          reduced: reducedMotion(),
          isActive: () => { const p = usePlayer.getState(); return p.playing && !!p.url && !!urlsRef.current?.includes(p.url); },
        });
        engine.current.setSubject(subRef.current);
      } catch { setFailed(true); }
    }).catch(() => setFailed(true));
    return () => { dead = true; engine.current?.dispose(); engine.current = null; };
  }, []);
  useEffect(() => { engine.current?.setSubject(subject); }, [subject]);

  return (
    <div className={`relative overflow-hidden ${className}`}>
      {failed ? <p className="grid h-full place-items-center text-ink-2">{t('stage.noWebgl')}</p>
        : <canvas ref={ref} className="absolute inset-0 size-full cursor-grab touch-none active:cursor-grabbing" role="img" aria-label={t('stage.aria')} />}
      <p className="pointer-events-none absolute bottom-6 right-6 text-xs text-ink-3">{t('stage.hint')}</p>
      {children}
    </div>
  );
}

/** Caption that obeys the bucket rules: a species name only for Known. */
export function StageCaption({ bucket, species, tax, subject, titled = true }: { bucket: Bucket; species?: Species; tax?: TaxonomyPlacement; subject: Subject | null; titled?: boolean }) {
  const { t } = useTranslation();
  const Icon = BUCKET[bucket].icon;
  const group = tax?.family ?? (subject?.plan ? t(`stage.plan.${subject.plan}`) : null);
  return (
    <div className="pointer-events-none">
      <p className="flex items-center gap-2 text-ink-2"><Icon size={16} color={BUCKET[bucket].light} aria-hidden />{t(BUCKET[bucket].labelKey)}</p>
      {titled && (bucket === 'known' && species
        ? <><p className="mt-1.5 text-[1.75rem] font-semibold leading-tight tracking-[-0.03em]">{species.common}</p><p className="italic text-ink-2">{species.scientific}</p></>
        : <p className="mt-1.5 text-[1.75rem] font-semibold leading-tight tracking-[-0.03em]">{t(`headline.${bucket}`)}</p>)}
      {bucket !== 'known' && bucket !== 'noise' && group && <p className="mt-1 max-w-sm text-ink-2">{t('stage.ghostNote', { group })}</p>}
      {bucket === 'noise' && <p className="mt-1 max-w-sm text-ink-2">{t('stage.noiseNote')}</p>}
    </div>
  );
}

export { subjectFor };
