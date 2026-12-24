import { ChevronDown, Menu as MenuIcon, X } from 'lucide-react';
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { NavLink, useLocation } from 'react-router';
import { groupAt, GROUPS, isAt, type PageGroup } from './pages';

const ALL = 'all';

/**
 * The header nav: one menu per page group (from md up), or one Menu button with every group on small screens.
 * A disclosure pattern: buttons with aria-expanded and a list of links; Escape, an outside click or a page change close it.
 */
export function NavMenu({ extra }: { extra?: ReactNode }) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const [open, setOpen] = useState<string | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const current = groupAt(pathname)?.label;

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
    className: `press relative flex h-9 items-center gap-1 whitespace-nowrap rounded-control px-3 ${open === id ? 'bg-surface-2 text-ink-1' : active ? 'text-ink-1' : 'text-ink-2 hover:text-ink-1'} ${active ? 'font-medium' : ''}`,
  });

  return (
    <nav ref={root} className="max-md:order-last md:min-w-0 md:flex-1" aria-label={t('nav.main')}>
      <ul className="hidden items-center gap-0.5 md:flex">
        {GROUPS.map((g) => (
          <li key={g.label} className="relative">
            <button type="button" {...trigger(g.label, current === g.label)}>
              {current === g.label && <span className="absolute inset-x-3 -bottom-[14px] h-0.5 rounded-full bg-brand-700" style={{ viewTransitionName: 'nav-mark' }} />}
              {t(g.label)}
              <ChevronDown size={14} aria-hidden className={`transition-transform duration-200 ${open === g.label ? 'rotate-180' : ''}`} />
            </button>
            {open === g.label && <Panel id={g.label} groups={[g]} pathname={pathname} className="left-0 w-80" />}
          </li>
        ))}
      </ul>
      <div className="md:hidden">
        <button type="button" {...trigger(ALL, false)} aria-label={t('nav.menu')}>
          {open === ALL ? <X size={20} aria-hidden /> : <MenuIcon size={20} aria-hidden />}
        </button>
        {open === ALL && <Panel id={ALL} groups={GROUPS} pathname={pathname} className="inset-x-3" titled extra={extra} />}
      </div>
    </nav>
  );
}

function Panel({ id, groups, pathname, className, titled, extra }: { id: string; groups: PageGroup[]; pathname: string; className: string; titled?: boolean; extra?: ReactNode }) {
  const { t } = useTranslation();
  return (
    <div id={`menu-${id}`} className={`pop rise absolute top-[calc(100%+0.625rem)] z-40 max-h-[calc(100vh-5.5rem)] overflow-y-auto p-2 ${className}`}
      style={{ animationDuration: '.18s' } as CSSProperties}>
      {groups.map((g) => (
        <div key={g.label}>
          {titled && <p className="px-3 pb-1 pt-3 text-[13px] text-ink-3">{t(g.label)}</p>}
          <ul>
            {g.pages.map((p) => (
              <li key={p.to}>
                <NavLink to={p.to} viewTransition
                  className={`press flex items-start gap-3 rounded-[10px] px-3 py-2.5 hover:bg-surface-3 ${isAt(p, pathname) ? 'bg-surface-3' : ''}`}>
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
      {extra && <div className="mt-2 border-t border-hairline p-2 pt-3">{extra}</div>}
    </div>
  );
}
