// Spotlight tour from frontendDocs/06. Each step changes state only through its deep link.
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate } from 'react-router';
import { sim } from '@/lib/format';
import { useApi } from '@/lib/hooks';
import type { Cluster, Metrics, Observation } from '@/lib/types';
import script from './script.json';

const fill = (route: string) => Object.entries(script.heroes).reduce((r, [k, v]) => r.replace(`{${k}}`, v), route);
const withStory = (route: string) => `${route}${route.includes('?') ? '&' : '?'}story=1`;
let last = 0;

export default function Story() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const { search, pathname } = useLocation();
  const on = new URLSearchParams(search).get('story') === '1';
  // opening a deep link with ?story=1 starts at the step that belongs to that page
  const [step, setStep] = useState(() => last || Math.max(0, script.steps.findIndex((s) => fill(s.route).split('?')[0] === pathname)));
  const [rect, setRect] = useState<DOMRect | null>(null);
  const current = script.steps[step]!;
  // caption numbers come from the hero items on screen, never typed by hand
  const hero = useApi<Observation>(`/observations/${script.heroes.HERO_OBS}`, on).data;
  const cluster = useApi<Cluster>(`/clusters/${script.heroes.HERO_CLUSTER}`, on).data;
  const metrics = useApi<Metrics>('/metrics', on).data;
  const closest = hero?.fusion.closest_known;
  const values = {
    species: closest?.species.common ?? '…', sim: closest ? sim(closest.similarity) : '…',
    threshold: metrics ? sim(1 - metrics.thresholds.tau_novel) : '…', nights: cluster?.nights ?? '…', sites: cluster?.sites.length ?? '…',
  };
  const caption = current.caption_key === 'story.s8' && hero?.explanation.source === 'adaption' ? 'story.s8_adaption' : current.caption_key;

  const go = useCallback((n: number) => {
    const next = Math.min(script.steps.length - 1, Math.max(0, n));
    last = next;
    setStep(next);
    setRect(null);
    void nav(withStory(fill(script.steps[next]!.route)), { viewTransition: true });
  }, [nav]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).matches('input,textarea,select')) return;
      if (!on) { if (e.key === 'S') go(last); return; }
      if (e.key === 'ArrowRight' || e.key === ' ') { e.preventDefault(); go(step + 1); }
      else if (e.key === 'ArrowLeft') go(step - 1);
      else if (e.key === 'Escape') void nav({ search: '' });
    };
    window.addEventListener('keydown', key, true);
    return () => window.removeEventListener('keydown', key, true);
  }, [on, step, go, nav]);

  // follow the target while it loads and animates in
  useEffect(() => {
    if (!on) return;
    let tries = 0;
    const measure = () => {
      const el = document.querySelector(current.target);
      if (el) {
        if (tries === 2) el.scrollIntoView({ block: 'nearest' });
        const r = el.getBoundingClientRect();
        setRect((p) => (p && Math.abs(p.top - r.top) < 1 && Math.abs(p.height - r.height) < 1 && Math.abs(p.left - r.left) < 1 ? p : r));
      } else if (tries === 15) console.warn(`story: target ${current.target} not found`);
      tries++;
    };
    const id = window.setInterval(measure, 140);
    return () => window.clearInterval(id);
  }, [on, current]);

  if (!on) return null;
  const below = rect && rect.top < window.innerHeight / 2;
  // a narrow target gets the caption beside it, so the card never hides what it points at
  const side = rect && rect.width < window.innerWidth * 0.55 ? (rect.left + rect.width / 2 < window.innerWidth / 2 ? 'right' : 'left') : null;
  return (
    <div className="pointer-events-none fixed inset-0 z-50">
      {rect ? (
        <div className="absolute rounded-card border-2 border-brand-700 transition-all duration-500 ease-out"
          style={{ top: rect.top - 6, left: rect.left - 6, width: rect.width + 12, height: rect.height + 12, boxShadow: '0 0 0 200vmax rgb(2 4 4 / .72)' }} />
      ) : <div className="absolute inset-0 bg-media/80" />}
      <div key={current.id} className={`rise pointer-events-auto absolute rounded-card bg-surface-1 p-5 shadow-2xl ${side ? `w-[min(440px,40vw)] ${side === 'right' ? 'right-6' : 'left-6'}` : 'left-1/2 w-[min(720px,92vw)] -translate-x-1/2'}`}
        style={rect ? (side || below ? { bottom: 24 } : { top: 24 }) : { top: '40%' }}>
        <p className="tag">{script.title} · {step + 1} / {script.steps.length}</p>
        <p className="mt-2 text-xl leading-snug">{t(caption, values)}</p>
        <div className="mt-4 flex items-center gap-2">
          <button className="btn" onClick={() => go(step - 1)} disabled={step === 0}>← {t('story.back')}</button>
          <button className="btn btn-primary" onClick={() => go(step + 1)} disabled={step === script.steps.length - 1}>{t('story.next')} →</button>
          <span className="flex flex-1 justify-center gap-1.5">{script.steps.map((s, i) => <span key={s.id} className={`h-1.5 rounded-full transition-all duration-300 ${i === step ? 'w-6 bg-brand-900' : 'w-1.5 bg-axis'}`} />)}</span>
          <button className="btn" onClick={() => void nav({ search: '' })}>Esc</button>
        </div>
      </div>
    </div>
  );
}
