import { AudioLines, MapPin, PawPrint, Search, type LucideIcon } from 'lucide-react';
import { useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { count } from '@/lib/format';
import { useAllObservations, useApi } from '@/lib/hooks';
import type { Overview } from '@/lib/types';
import { GROUPS } from './pages';

interface Option { key: string; icon: LucideIcon; label: string; sub?: string; note: string; to: string }
const PAGES = GROUPS.flatMap((g) => g.pages);
const MOST = 8;

/** Search with suggestions: species in the archive, recording sites and pages. "/" focuses it from anywhere. */
export function SearchBox() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState('');
  const [at, setAt] = useState(-1);
  const all = useAllObservations(open);
  const overview = useApi<Overview>('/overview', open);

  useEffect(() => {
    const key = (e: globalThis.KeyboardEvent) => {
      if (e.key !== '/' || e.metaKey || e.ctrlKey || (e.target as HTMLElement).matches('input,textarea,select')) return;
      e.preventDefault();
      input.current?.focus();
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  }, []);

  const species = useMemo(() => {
    const by = new Map<string, { common: string; scientific: string; n: number }>();
    for (const r of all.data ?? []) {
      if (r.bucket !== 'known' || !r.headline_species) continue;
      const s = by.get(r.headline_species.key);
      if (s) s.n++; else by.set(r.headline_species.key, { common: r.headline_species.common, scientific: r.headline_species.scientific, n: 1 });
    }
    return [...by].sort((a, b) => b[1].n - a[1].n);
  }, [all.data]);

  const text = q.trim().toLowerCase();
  const options = useMemo((): Option[] => {
    const has = (...xs: string[]) => xs.some((x) => x.toLowerCase().includes(text));
    const animals = species.filter(([, s]) => has(s.common, s.scientific))
      .map(([key, s]): Option => ({ key: `s-${key}`, icon: PawPrint, label: s.common, sub: s.scientific, note: count(s.n), to: `/feed?q=${encodeURIComponent(s.common.toLowerCase())}` }));
    if (!text) return animals.slice(0, 5);
    const pages = PAGES.filter((p) => has(t(p.label))).map((p): Option => ({ key: p.to, icon: p.icon, label: t(p.label), note: t('top.page'), to: p.to }));
    const sites = (overview.data?.sites ?? []).filter((s) => has(s.name)).map((s): Option => ({ key: s.id, icon: MapPin, label: s.name, note: t('feed.site'), to: `/feed?site=${s.id}` }));
    const ids = text.length > 4 ? (all.data ?? []).filter((r) => r.id.includes(text)).slice(0, 4).map((r): Option => ({ key: r.id, icon: AudioLines, label: r.id, note: t(`headline.${r.bucket}`), to: `/obs/${r.id}` })) : [];
    return [...animals.slice(0, 5), ...pages.slice(0, 3), ...sites.slice(0, 4), ...ids].slice(0, MOST);
  }, [text, species, overview.data, all.data, t]);

  const go = (to: string) => { setOpen(false); setQ(''); setAt(-1); input.current?.blur(); void nav(to, { viewTransition: true }); };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const picked = options[at];
    if (picked) go(picked.to);
    else if (text) go(/^obs_\d+$/.test(text) ? `/obs/${text}` : `/feed?q=${encodeURIComponent(text)}`);
  };
  const keys = (e: KeyboardEvent) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      setOpen(true);
      setAt((a) => (options.length ? (a + (e.key === 'ArrowDown' ? 1 : -1) + options.length + (a < 0 && e.key === 'ArrowUp' ? 1 : 0)) % options.length : -1));
    } else if (e.key === 'Escape') { setOpen(false); input.current?.blur(); }
  };
  const list = open && options.length > 0;

  return (
    <form onSubmit={submit} role="search" className="relative h-9 w-9 lg:w-56" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) { setOpen(false); setAt(-1); } }}>
      <input ref={input} value={q} onChange={(e) => { setQ(e.target.value); setAt(-1); setOpen(true); }} onFocus={() => setOpen(true)} onKeyDown={keys}
        role="combobox" aria-expanded={list} aria-controls="search-options" aria-autocomplete="list" aria-activedescendant={list && at >= 0 ? `search-${at}` : undefined} autoComplete="off"
        className="field peer absolute right-0 top-0 h-9 w-9 cursor-pointer p-0! focus:pl-3! focus:pr-8! lg:pl-3! lg:pr-8! placeholder:text-transparent transition-[width,border-color] duration-300 focus:z-10 focus:w-64 focus:cursor-text focus:bg-surface-2! focus:placeholder:text-ink-3 lg:w-56 lg:cursor-text lg:placeholder:text-ink-3"
        placeholder={t('top.search')} aria-label={t('top.search')} />
      <Search size={14} className="pointer-events-none absolute right-[11px] top-1/2 z-10 -translate-y-1/2 text-ink-2 peer-focus:z-20" aria-hidden />
      {list && (
        <div className="pop rise absolute right-0 top-[calc(100%+.625rem)] z-40 w-[22rem] max-w-[calc(100vw-2rem)] p-2" style={{ animationDuration: '.18s' }}>
          {!text && <p className="px-3 pb-1.5 pt-1.5 text-[13px] text-ink-3">{t('top.common')}</p>}
          <ul id="search-options" role="listbox" aria-label={t('top.search')}>
            {options.map((o, i) => (
              <li key={o.key} id={`search-${i}`} role="option" aria-selected={i === at} onMouseEnter={() => setAt(i)} onMouseDown={(e) => e.preventDefault()} onClick={() => go(o.to)}
                className={`press flex cursor-pointer items-center gap-3 rounded-[10px] px-3 py-2 ${i === at ? 'bg-surface-3' : ''}`}>
                <o.icon size={15} className="shrink-0 text-brand-700" aria-hidden />
                <span className="min-w-0 flex-1 truncate"><span className="font-medium">{o.label}</span>{o.sub && <i className="ml-2 text-ink-2">{o.sub}</i>}</span>
                <span className="shrink-0 text-xs tabular-nums text-ink-2">{o.note}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </form>
  );
}
