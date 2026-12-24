// Spotlight tour. Each step changes state only through its deep link.
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, ArrowRight } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate } from 'react-router';
import { api, ApiError } from '@/lib/api';
import { sim } from '@/lib/format';
import { useApi } from '@/lib/hooks';
import type { Cluster, InboxItem, Metrics, Observation } from '@/lib/types';
import script from './script.json';

type Heroes = typeof script.heroes;
const fill = (route: string, heroes: Heroes) => Object.entries(heroes).reduce((r, [k, v]) => r.replace(`{${k}}`, v), route);

/** The scripted example when the data has it, else the highest-ranked recording that belongs to a group. */
async function findHeroes(): Promise<Heroes> {
  try {
    await api.get(`/observations/${script.heroes.HERO_OBS}`);
    return script.heroes;
  } catch (e) {
    if (!(e instanceof ApiError && e.status === 404)) throw e;
  }
  for (const item of await api.get<InboxItem[]>('/inbox')) {
    if (item.kind !== 'observation') continue;
    const o = await api.get<Observation>(`/observations/${item.ref_id}`);
    if (o.audio && o.cluster_id && o.fusion.closest_known) return { HERO_OBS: o.id, HERO_CLUSTER: o.cluster_id };
  }
  return script.heroes;
}
const withStory = (route: string) => `${route}${route.includes('?') ? '&' : '?'}story=1`;
let last = 0;

export default function Story() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const { search, pathname } = useLocation();
  const on = new URLSearchParams(search).get('story') === '1';
  const heroes = useQuery({ queryKey: ['story-heroes'], queryFn: findHeroes, enabled: on, staleTime: Infinity }).data;
  const hero = useApi<Observation>(`/observations/${heroes?.HERO_OBS}`, on && !!heroes).data;
  // steps that need something this example does not have are left out
  const steps = script.steps.filter((s) => (!s.route.includes('audio=isolated') || !hero || hero.audio?.isolated_url) && (!s.route.includes('whatif=image_off') || !hero || (hero.audio && hero.image)));
  // opening a deep link with ?story=1 starts at the step that belongs to that page
  const [step, setStep] = useState(() => last || Math.max(0, script.steps.findIndex((s) => fill(s.route, script.heroes).split('?')[0] === pathname)));
  const [rect, setRect] = useState<DOMRect | null>(null);
  const at = Math.min(step, steps.length - 1);
  const current = steps[at]!;
  // caption numbers come from the hero items on screen, never typed by hand
  const cluster = useApi<Cluster>(`/clusters/${heroes?.HERO_CLUSTER}`, on && !!heroes).data;
  const metrics = useApi<Metrics>('/metrics', on).data;
  const closest = hero?.fusion.closest_known;
  const values = {
    species: closest?.species.common ?? '…', sim: closest ? sim(closest.similarity) : '…',
    threshold: metrics ? sim(1 - metrics.thresholds.tau_novel) : '…', nights: cluster?.nights ?? '…', sites: cluster?.sites.length ?? '…',
  };
  const caption = current.caption_key === 'story.s8' && hero?.explanation.source === 'adaption' ? 'story.s8_adaption' : current.caption_key;

  const go = useCallback((n: number) => {
    const next = Math.min(steps.length - 1, Math.max(0, n));
    last = next;
    setStep(next);
    setRect(null);
    void nav(withStory(fill(steps[next]!.route, heroes ?? script.heroes)), { viewTransition: true });
  }, [nav, steps, heroes]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).matches('input,textarea,select')) return;
      if (!on) { if (e.key === 'S') go(last); return; }
      if (e.key === 'ArrowRight' || e.key === ' ') { e.preventDefault(); go(at + 1); }
      else if (e.key === 'ArrowLeft') go(at - 1);
      else if (e.key === 'Escape') void nav({ search: '' });
    };
    window.addEventListener('keydown', key, true);
    return () => window.removeEventListener('keydown', key, true);
  }, [on, at, go, nav]);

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
          style={{ top: rect.top - 6, left: rect.left - 6, width: rect.width + 12, height: rect.height + 12, boxShadow: '0 0 0 200vmax color-mix(in oklab, var(--color-plane) 78%, transparent)' }} />
      ) : <div className="absolute inset-0 bg-media/80" />}
      <div key={current.id} className={`pop rise pointer-events-auto absolute p-6 ${side ? `w-[min(440px,40vw)] ${side === 'right' ? 'right-6' : 'left-6'}` : 'left-1/2 w-[min(720px,92vw)] -translate-x-1/2'}`}
        style={rect ? (side || below ? { bottom: 24 } : { top: 24 }) : { top: '40%' }}>
        <p className="tag">{script.title} · {at + 1} / {steps.length}</p>
        <p className="mt-2 text-[1.375rem] font-medium leading-snug tracking-[-0.02em]">{t(caption, values)}</p>
        <div className="mt-5 flex items-center gap-2">
          <button className="btn" onClick={() => go(at - 1)} disabled={at === 0}><ArrowLeft size={16} aria-hidden />{t('story.back')}</button>
          <button className="btn btn-primary" onClick={() => go(at + 1)} disabled={at === steps.length - 1}>{t('story.next')}<ArrowRight size={16} aria-hidden /></button>
          <span className="flex flex-1 justify-center gap-1.5">{steps.map((s, i) => <span key={s.id} className={`h-1.5 rounded-full transition-all duration-300 ${i === at ? 'w-6 bg-brand-700' : 'w-1.5 bg-axis'}`} />)}</span>
          <button className="btn btn-quiet" onClick={() => void nav({ search: '' })}>{t('story.end')}</button>
        </div>
      </div>
    </div>
  );
}
