import { ChevronDown, Menu as MenuIcon } from 'lucide-react';
import { useEffect, useRef, useState, type CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import { NavLink, useLocation } from 'react-router';
import { GROUPS, type PageGroup } from './pages';

const ALL = 'all';

/**
 * The header nav: one menu per page group (from md up), or one Menu button with every group on small screens.
 * A disclosure pattern: buttons with aria-expanded and a list of links; Escape, an outside click or a page change close it.
 */
export function NavMenu() {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const [open, setOpen] = useState<string | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const current = GROUPS.find((g) => g.pages.some((p) => pathname === p.to || pathname.startsWith(`${p.to}/`)))?.label;

  useEffect(() => setOpen(null), [pathname]);
  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(null); };
    const key = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      root.current?.querySelector<HTMLButtonElement>(`[aria-controls="menu-${CSS.escape(open)}"]`)?.focus();
      setOpen(null);
    };
    document.addEventListener('pointerdown', away);
    document.addEventListener('keydown', key);
    return () => { document.removeEventListener('pointerdown', away); document.removeEventListener('keydown', key); };
  }, [open]);

  const trigger = (id: string, active: boolean) => ({
    'aria-expanded': open === id,
    'aria-controls': `menu-${id}`,
    onClick: () => setOpen((o) => (o === id ? null : id)),
    // once one menu is open, moving to another trigger switches to it, as in a menu bar
    onPointerEnter: (e: React.PointerEvent) => { if (e.pointerType === 'mouse' && open && open !== id) setOpen(id); },
    className: `press relative flex h-16 items-center gap-1 whitespace-nowrap px-3 ${active || open === id ? 'text-ink-1' : 'text-ink-2 hover:text-ink-1'} ${active ? 'font-medium' : ''}`,
  });

  return (
    <nav ref={root} className="min-w-0 flex-1" aria-label={t('nav.main')}>
      <ul className="hidden items-center md:flex">
        {GROUPS.map((g) => (
          <li key={g.label} className="relative">
            <button type="button" {...trigger(g.label, current === g.label)}>
              {current === g.label && <span className="absolute inset-x-3 bottom-0 h-0.5 rounded-t bg-brand-700" style={{ viewTransitionName: 'nav-mark' }} />}
              {t(g.label)}
              <ChevronDown size={14} aria-hidden className={`transition-transform duration-200 ${open === g.label ? 'rotate-180' : ''}`} />
            </button>
            {open === g.label && <Panel id={g.label} groups={[g]} pathname={pathname} className="left-0 w-80" />}
          </li>
        ))}
      </ul>
      <div className="md:hidden">
        <button type="button" {...trigger(ALL, false)} aria-label={t('nav.menu')}>
          <MenuIcon size={18} aria-hidden />{t('nav.menu')}
        </button>
        {open === ALL && <Panel id={ALL} groups={GROUPS} pathname={pathname} className="inset-x-3" titled />}
      </div>
    </nav>
  );
}

function Panel({ id, groups, pathname, className, titled }: { id: string; groups: PageGroup[]; pathname: string; className: string; titled?: boolean }) {
  const { t } = useTranslation();
  return (
    <div id={`menu-${id}`} className={`card rise absolute top-[calc(100%-0.25rem)] z-40 !bg-plane/95 backdrop-blur-xl max-h-[calc(100vh-5rem)] overflow-y-auto p-1.5 shadow-2xl ${className}`}
      style={{ animationDuration: '.18s' } as CSSProperties}>
      {groups.map((g) => (
        <div key={g.label}>
          {titled && <p className="px-3 pb-1 pt-2.5 font-mono text-[11px] uppercase tracking-[0.08em] text-ink-2">{t(g.label)}</p>}
          <ul>
            {g.pages.map((p) => (
              <li key={p.to}>
                <NavLink to={p.to} viewTransition
                  className={({ isActive }) => `press flex items-start gap-3 rounded-lg px-3 py-2.5 hover:bg-mist ${isActive || pathname.startsWith(`${p.to}/`) ? 'bg-mist' : ''}`}>
                  <p.icon size={17} className="mt-0.5 shrink-0 text-brand-700" aria-hidden />
                  <span className="min-w-0">
                    <span className="block font-medium text-ink-1">{t(p.label)}</span>
                    <span className="mt-0.5 block text-[13px] leading-snug text-ink-2">{t(p.blurb)}</span>
                  </span>
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}
