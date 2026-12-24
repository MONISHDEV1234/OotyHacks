import type { CSSProperties, ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation } from 'react-router';
import { groupAt, isAt } from '@/app/pages';
import { useSeen } from '@/lib/hooks';

/** A panel: what it is (title), one plain line on how to read it (sub), controls on the right (aside). `flush`: the content reaches the sides, for tables. */
export function Card({ tag, title, sub, aside, children, i = 0, className = '', story, flush = false }: {
  tag?: string; title?: ReactNode; sub?: ReactNode; aside?: ReactNode; children?: ReactNode; i?: number; className?: string; story?: string; flush?: boolean;
}) {
  const heading = title ?? tag;
  const [ref, seen] = useSeen<HTMLElement>();
  return (
    <section ref={ref} data-wait={!seen || undefined} className={`card rise relative ${flush ? 'overflow-hidden pt-5 sm:pt-6' : 'p-5 sm:p-6'} ${className}`} style={{ '--i': i } as CSSProperties} data-story={story}>
      {(heading || aside) && (
        <header className={`flex flex-wrap items-start justify-between gap-x-6 gap-y-3 ${flush ? 'mb-2 px-5 sm:px-6' : children ? 'mb-5' : ''}`}>
          <div className="min-w-0">
            {heading && <h2 className="text-[1.0625rem] font-semibold leading-snug tracking-[-0.012em] max-sm:pr-8">{heading}</h2>}
            {sub && <p className="mt-1 max-w-[68ch] text-ink-2">{sub}</p>}
          </div>
          {aside}
        </header>
      )}
      {children}
    </section>
  );
}

/** The one large heading size, for page names and for the sections of the landing page. */
export const HEADING = 'text-[clamp(1.75rem,2.7vw,2.6rem)] font-semibold leading-[1.12] tracking-[-0.036em]';

/** The page's name, in one line with the other pages of its section: the title is also the way to the next page. */
export function PageTitle({ title, sub, children }: { title: string; sub?: string; children?: ReactNode }) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const group = groupAt(pathname);
  return (
    <header className="mb-8 flex flex-wrap items-end justify-between gap-x-10 gap-y-5 pt-9 lg:pt-12">
      <div className="min-w-0">
        <nav aria-label={group ? t('nav.section', { name: t(group.label) }) : undefined} className="flex flex-wrap items-baseline gap-x-6 gap-y-0.5 lg:gap-x-8">
          {(group?.pages ?? []).map((p) => (isAt(p, pathname)
            ? <h1 key={p.to} className={HEADING}>{title}</h1>
            : <Link key={p.to} to={p.to} viewTransition className={`${HEADING} press text-ink-1/42 hover:text-ink-1/80 max-sm:text-xl`}>{t(p.label)}</Link>))}
          {!group && <h1 className={HEADING}>{title}</h1>}
        </nav>
        {sub && <p className="mt-3 max-w-2xl text-[1.0625rem] leading-relaxed text-ink-2">{sub}</p>}
      </div>
      {children}
    </header>
  );
}
