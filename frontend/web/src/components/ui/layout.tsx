import type { CSSProperties, ReactNode } from 'react';
import { useSeen } from '@/lib/hooks';

/** A panel. Titles carry hierarchy through size and weight; `tag` is only shown when there is no title. */
export function Card({ tag, title, aside, children, i = 0, className = '', story }: {
  tag?: string; title?: ReactNode; aside?: ReactNode; children: ReactNode; i?: number; className?: string; story?: string;
}) {
  const heading = title ?? tag;
  const [ref, seen] = useSeen<HTMLElement>();
  return (
    <section ref={ref} data-wait={!seen || undefined} className={`card rise p-5 ${className}`} style={{ '--i': i } as CSSProperties} data-story={story}>
      {(heading || aside) && (
        <header className="mb-4 flex items-center justify-between gap-3">
          {heading && <h2 className="text-[15px] font-semibold leading-tight tracking-[-0.01em]">{heading}</h2>}
          {aside}
        </header>
      )}
      {children}
    </section>
  );
}

export function PageTitle({ title, sub, children }: { tag?: string; title: string; sub?: string; children?: ReactNode }) {
  return (
    <header className="rise mb-6 mt-2 flex flex-wrap items-end justify-between gap-4 border-b border-hairline pb-5">
      <div>
        <h1 className="text-[2rem] font-semibold leading-none tracking-[-0.03em]">{title}</h1>
        {sub && <p className="mt-2 max-w-2xl text-[15px] text-ink-2">{sub}</p>}
      </div>
      {children}
    </header>
  );
}
