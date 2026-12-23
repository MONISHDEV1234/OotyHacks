import { Pause, Play, Search, X } from 'lucide-react';
import { Backdrop } from '@/components/stage/Backdrop';
import { useEffect, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { NavLink, Outlet, ScrollRestoration, useLocation, useNavigate, useNavigation, useSearchParams } from 'react-router';
import { NavMenu } from './NavMenu';
import { ErrorBoundary } from '@/components/ui/states';
import Story from '@/features/story/Story';
import { Tutorial } from '@/features/home/Tutorial';
import { useApi } from '@/lib/hooks';
import { OFFLINE } from '@/lib/offline';
import { usePlayer } from '@/lib/player';

const JUMP: Record<string, string> = { h: '/', o: '/observations', f: '/feed', d: '/discover', i: '/inbox' };

export default function Shell() {
  const { t, i18n } = useTranslation();
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const { pathname } = useLocation();
  const [help, setHelp] = useState(false);
  const health = useApi<{ mode: string }>('/health');
  const loading = useNavigation().state !== 'idle';

  const lang = params.get('lang');
  // ?lang= overrides for that page only; just the toggle saves a preference
  useEffect(() => { void i18n.changeLanguage(lang === 'ta' || lang === 'en' ? lang : (localStorage.getItem('lang') ?? 'en')); }, [lang, i18n]);
  useEffect(() => { document.documentElement.lang = i18n.language; }, [i18n.language]);
  const toggleLanguage = () => {
    const next = i18n.language === 'ta' ? 'en' : 'ta';
    localStorage.setItem('lang', next);
    void i18n.changeLanguage(next);
    if (lang) setParams((p) => { p.delete('lang'); return p; }, { replace: true });
  };
  useEffect(() => { if (params.get('present') === '1') sessionStorage.setItem('present', '1'); document.documentElement.dataset.present = sessionStorage.getItem('present') ?? ''; }, [params]);

  useEffect(() => {
    let g = 0;
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).matches('input,textarea,select') || e.metaKey || e.ctrlKey) return;
      if (e.key === '?') setHelp((v) => !v);
      else if (e.key === 'g') g = Date.now();
      else if (Date.now() - g < 900 && JUMP[e.key]) { g = 0; void nav(JUMP[e.key]!, { viewTransition: true }); }
      else if (e.key === 'Escape') setHelp(false);
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  }, [nav]);

  const search = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const q = String(new FormData(e.currentTarget).get('q') ?? '').trim().toLowerCase();
    if (q) void nav(/^obs_\d+$/.test(q) ? `/obs/${q}` : `/feed?q=${encodeURIComponent(q)}`, { viewTransition: true });
  };

  return (
    <div className="min-h-screen">
      <Backdrop />
      <ScrollRestoration getKey={(l) => l.pathname} />
      <div aria-hidden className={`nav-progress${loading ? ' on' : ''}`} />
      <header className="glass sticky top-0 z-30 border-b border-white/5" style={{ viewTransitionName: 'header' }}>
        <div className="mx-auto flex h-16 max-w-[1600px] items-center gap-4 px-5 lg:gap-6">
          <NavLink to="/" viewTransition className="flex shrink-0 items-center gap-2" aria-label="Shola">
            <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden><circle cx="12" cy="12" r="10.5" fill="none" stroke="var(--color-ink-1)" strokeWidth="1.5" /><path d="M5 13h3l2-5 3 9 2-6 1 2h3" fill="none" stroke="var(--color-brand-700)" strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" /></svg>
            <span className="text-[17px] font-semibold tracking-[-0.03em]">Shola</span>
          </NavLink>
          <NavMenu />
          <div className="flex shrink-0 items-center gap-2">
            {pathname === '/' && <Tutorial />}
            <form onSubmit={search} className="relative h-9 w-9 lg:w-52">
              <input name="q" className="field peer absolute right-0 top-0 h-9 w-9 cursor-pointer bg-white/5! border-white/10! pl-3! pr-8! placeholder:text-transparent transition-[width] duration-300 focus:z-10 focus:w-64 focus:cursor-text focus:bg-plane! focus:placeholder:text-ink-2 lg:w-52 lg:cursor-text lg:placeholder:text-ink-2"
                placeholder={t('top.search')} aria-label={t('top.search')} />
              <Search size={14} className="pointer-events-none absolute right-[11px] top-1/2 z-10 -translate-y-1/2 text-ink-2 peer-focus:z-20" aria-hidden />
            </form>
            {import.meta.env.VITE_MOCKS === '1' && <span className="whitespace-nowrap rounded-md border border-status-warning/40 px-2 py-0.5 font-mono text-[11px] font-semibold uppercase text-status-warning" title={t('mock.ribbon')}>{t('mock.short')}</span>}
            {OFFLINE && <span className="whitespace-nowrap rounded-md border border-status-warning/40 px-2 py-0.5 font-mono text-[11px] font-semibold uppercase text-status-warning" title={t('offline.ribbon')}>{t('offline.short')}</span>}
            <span className={`size-2 rounded-full ${health.error ? 'bg-status-critical' : 'bg-status-good'}`} title={health.error ? t('top.offline') : (health.data?.mode ?? '…')} role="img" aria-label={health.error ? t('top.offline') : `API ${health.data?.mode ?? ''}`} />
            <button className="btn !px-3 !py-1.5" onClick={toggleLanguage} aria-label={t('top.language')}>{i18n.language === 'ta' ? 'EN' : 'த'}</button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[1600px] px-5 pb-24 pt-4" style={{ viewTransitionName: 'page' }}>
        <ErrorBoundary key={pathname}><Outlet /></ErrorBoundary>
      </main>

      <MiniPlayer />
      <Story />
      {help && (
        <div role="dialog" aria-label={t('help.title')} className="fixed inset-0 z-50 grid place-items-center bg-ink-1/25 backdrop-blur-sm" onClick={() => setHelp(false)}>
          <dl className="card rise grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 p-6">
            {[['g h / o / f / d / i', 'help.jump'], ['j / k', 'help.move'], ['Enter', 'help.open'], ['Space', 'help.play'], ['l', 'help.loop'], ['i', 'help.isolate'], ['?', 'help.toggle']].map(([k, d]) => (
              <div key={k} className="contents"><dt className="font-mono">{k}</dt><dd>{t(d!)}</dd></div>
            ))}
          </dl>
        </div>
      )}
    </div>
  );
}

function MiniPlayer() {
  const { t } = useTranslation();
  const { url, label, playing, time, duration, toggle, stop } = usePlayer();
  const { pathname } = useLocation();
  // the evidence board and soundscape have their own controls
  if (!url || (!playing && time === 0) || /^\/(obs|soundscape)/.test(pathname)) return null;
  return (
    <div className="card rise fixed bottom-4 right-4 z-40 flex w-72 items-center gap-3 p-2.5 shadow-lg">
      <button className="btn btn-primary !p-2" onClick={() => void toggle(url, label)} aria-label={playing ? t('player.pause') : t('player.play')}>{playing ? <Pause size={14} /> : <Play size={14} />}</button>
      <div className="min-w-0 flex-1">
        <p className="truncate font-mono text-xs">{label}</p>
        <div className="mt-1 h-1 rounded-full bg-hairline"><div className="h-full rounded-full bg-brand-700" style={{ width: `${duration ? (time / duration) * 100 : 0}%` }} /></div>
      </div>
      <button className="p-1" onClick={stop} aria-label={t('player.close')}><X size={14} /></button>
    </div>
  );
}
