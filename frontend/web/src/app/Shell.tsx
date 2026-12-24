import { Pause, Play, X } from 'lucide-react';
import { useEffect, useLayoutEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, Outlet, ScrollRestoration, useLocation, useNavigate, useNavigation, useNavigationType, useSearchParams } from 'react-router';
import { Backdrop } from '@/components/stage/Backdrop';
import { ErrorBoundary } from '@/components/ui/states';
import Story from '@/features/story/Story';
import { Tutorial } from '@/features/home/Tutorial';
import { useApi, useOnline, useScrolled } from '@/lib/hooks';
import { OFFLINE } from '@/lib/offline';
import type { Health } from '@/lib/types';
import { usePlayer } from '@/lib/player';
import { NavMenu } from './NavMenu';
import { groupAt, isAt } from './pages';
import { SearchBox } from './SearchBox';
import { Wordmark } from './Wordmark';

const JUMP: Record<string, string> = { h: '/', o: '/observations', f: '/feed', d: '/discover', i: '/inbox' };

export default function Shell() {
  const { t, i18n } = useTranslation();
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const { pathname } = useLocation();
  const [help, setHelp] = useState(false);
  const health = useApi<Health>('/health');
  const online = useOnline();
  const scrolled = useScrolled();
  const mock = import.meta.env.VITE_MOCKS === '1' || health.data?.store === 'fixtures';
  const loading = useNavigation().state !== 'idle';
  // a link opens a page at its top; only going back or reloading returns to where you were (ScrollRestoration below)
  const how = useNavigationType();
  useLayoutEffect(() => { if (how === 'PUSH') window.scrollTo(0, 0); }, [pathname]); // eslint-disable-line react-hooks/exhaustive-deps

  const lang = params.get('lang');
  // ?lang= overrides for that page only; just the toggle saves a preference
  useEffect(() => { void i18n.changeLanguage(lang === 'ta' || lang === 'en' ? lang : (localStorage.getItem('lang') ?? 'en')); }, [lang, i18n]);
  useEffect(() => { document.documentElement.lang = i18n.language; }, [i18n.language]);
  // the browser tab names the page
  const page = groupAt(pathname)?.pages.find((x) => isAt(x, pathname));
  useEffect(() => { document.title = page ? `${t(page.label)} · VANA` : `VANA · ${t('foot.name')}`; }, [page, t]);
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

  const language = (
    <button className="btn btn-quiet !min-w-9 !px-2" onClick={toggleLanguage} aria-label={t('top.language')}>{i18n.language === 'ta' ? 'EN' : 'த'}</button>
  );
  const note = 'whitespace-nowrap rounded-full px-2.5 py-1 text-[13px] font-medium leading-none';
  return (
    <div className="relative isolate flex min-h-screen flex-col overflow-x-clip">
      <a href="#main" className="btn btn-primary fixed left-4 top-3 z-50 -translate-y-20 focus-visible:translate-y-0">{t('top.skip')}</a>
      <Backdrop />
      <div aria-hidden className={`nav-progress${loading ? ' on' : ''}`} />
      <header className={`sticky top-0 z-30 border-b transition-[background-color,border-color] duration-300 ${scrolled ? 'glass border-hairline' : 'border-transparent'}`} style={{ viewTransitionName: 'header' }}>
        <div className="wrap flex h-16 items-center gap-2 lg:gap-5">
          <Link to="/" viewTransition className="press mr-auto flex h-9 shrink-0 items-center rounded-md md:mr-2" aria-label="VANA" title="Visual and Acoustic Nature Analysis"><Wordmark /></Link>
          <NavMenu extra={<span className="flex items-center justify-between gap-3 px-1 text-ink-2">{t('top.language')}{language}</span>} />
          <div className="flex shrink-0 items-center gap-2">
            {mock && <span className={`${note} bg-[color-mix(in_oklab,var(--color-status-warning)_16%,var(--color-surface-1))] text-status-warning max-sm:hidden`} title={t('mock.ribbon')}>{t('mock.short')}</span>}
            {OFFLINE && <span className={`${note} bg-status-warning/15 text-status-warning`} title={t('offline.ribbon')}>{t('offline.short')}</span>}
            {!OFFLINE && !online && health.data && <span className={`${note} bg-status-good/15 text-status-good`} title={t('top.localHint')} role="status">{t('top.local')}</span>}
            {health.error && <span className={`${note} bg-status-critical/15 text-status-critical`} role="status">{t('top.offline')}</span>}
            {pathname === '/' && <Tutorial />}
            <SearchBox />
            <span className="max-md:hidden">{language}</span>
          </div>
        </div>
        {mock && <p className="bg-status-warning/15 py-0.5 text-center text-xs font-medium text-status-warning sm:hidden">{t('mock.short')}</p>}
      </header>
      <main id="main" tabIndex={-1} className="wrap flex-1 pb-20 outline-none" style={{ viewTransitionName: 'page' }}>
        <ErrorBoundary key={pathname}><Outlet /></ErrorBoundary>
      </main>
      {/* after the page: a list sets its own scroll position first, and this one must win */}
      <ScrollRestoration getKey={(l) => l.pathname} />
      <footer className="no-print border-t border-hairline">
        <div className="wrap flex flex-wrap items-center gap-x-8 gap-y-3 py-7 text-ink-2">
          <span className="flex items-center gap-4"><Wordmark className="!h-3 text-ink-1" />{t('foot.name')}</span>
          <span className="sm:ml-auto">{t('foot.event')}</span>
          <button className="press flex items-center gap-2 hover:text-ink-1" onClick={() => setHelp(true)}><kbd className="rounded-md bg-surface-2 px-1.5 font-mono text-xs leading-5 text-ink-1">?</kbd>{t('help.title')}</button>
        </div>
      </footer>

      <MiniPlayer />
      <Story />
      {help && (
        <div role="dialog" aria-modal="true" aria-label={t('help.title')} className="fixed inset-0 z-50 grid place-items-center bg-plane/60 p-4 backdrop-blur-md" onClick={() => setHelp(false)}>
          <div className="pop rise p-7">
            <h2 className="mb-5 text-xl font-semibold tracking-[-0.02em]">{t('help.title')}</h2>
            <dl className="grid grid-cols-[auto_1fr] items-center gap-x-8 gap-y-3">
              {[['/', 'help.search'], ['g', 'help.jump', 'h o f d i'], ['j k', 'help.move'], ['Enter', 'help.open'], ['Space', 'help.play'], ['l', 'help.loop'], ['i', 'help.isolate'], ['?', 'help.toggle']].map(([k, d, then]) => (
                <div key={k} className="contents">
                  <dt className="flex gap-1">{[...(k === 'Enter' || k === 'Space' ? [k] : k!.split(' ')), ...(then?.split(' ') ?? [])].map((x) => <kbd key={x} className="min-w-6 rounded-md bg-surface-3 px-1.5 text-center font-mono text-xs leading-6">{x}</kbd>)}</dt>
                  <dd className="text-ink-2">{t(d!)}</dd>
                </div>
              ))}
            </dl>
          </div>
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
    <div className="pop rise fixed bottom-5 right-5 z-40 flex w-80 max-w-[calc(100vw-2.5rem)] items-center gap-3 p-3">
      <button className="btn btn-primary btn-icon shrink-0" onClick={() => void toggle(url, label)} aria-label={playing ? t('player.pause') : t('player.play')}>{playing ? <Pause size={15} /> : <Play size={15} />}</button>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium">{label}</p>
        <div className="mt-1.5 h-1 rounded-full bg-surface-3"><div className="h-full rounded-full bg-brand-700" style={{ width: `${duration ? (time / duration) * 100 : 0}%` }} /></div>
      </div>
      <button className="btn btn-quiet btn-sm btn-icon" onClick={stop} aria-label={t('player.close')}><X size={15} /></button>
    </div>
  );
}
