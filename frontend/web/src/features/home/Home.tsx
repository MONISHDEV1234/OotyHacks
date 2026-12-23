import { ArrowRight, ChevronDown, Play } from 'lucide-react';
import type { CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { GROUPS } from '@/app/pages';
import { Query, Skeleton } from '@/components/ui/states';
import { count } from '@/lib/format';
import { reducedMotion, useAllObservations } from '@/lib/hooks';
import type { ObservationSummary } from '@/lib/types';
import { Tutorial } from './Tutorial';

/** The landing page: the hologram forest (Backdrop) behind a short headline and two actions, then a map of the pages. */
export default function Home() {
  const all = useAllObservations();
  const fallback = <div className="grid min-h-[calc(100vh-4rem)] items-end pb-14"><Skeleton className="h-28 max-w-xl" /></div>;
  return (
    <>
      <Query q={all} fallback={fallback}>{(rows) => <Hero rows={rows} />}</Query>
      <Explore />
    </>
  );
}

function Hero({ rows }: { rows: ObservationSummary[] }) {
  const { t } = useTranslation();
  const unfamiliar = rows.filter((r) => r.bucket === 'unfamiliar').length;
  const toExplore = () => document.getElementById('explore')?.scrollIntoView({ behavior: reducedMotion() ? 'auto' : 'smooth' });
  return (
    <section className="relative -mx-5 grid min-h-[calc(100vh-4rem)] items-end px-5 pb-14">
      {/* a scrim keeps the headline readable over the forest; on wide screens it starts at the window edge, not the column */}
      <div className="absolute right-5 top-4 z-10"><Tutorial /></div>
      <div aria-hidden className="pointer-events-none absolute inset-y-0 left-0 w-full bg-linear-to-tr from-plane/90 via-plane/30 to-transparent lg:left-[calc(50%-50vw)] lg:w-[55vw]" />
      <div className="relative">
        {/* two words on screen; the full sentence stays for screen readers */}
        <h1 className="rise text-[clamp(2.2rem,4vw,3.6rem)] font-semibold leading-none tracking-[-0.045em]">
          {t('overview.title')}<span className="sr-only">. {t('overview.h1', { n: count(rows.length) })} {t('overview.h2', { u: count(unfamiliar) })}</span>
        </h1>
        <div className="rise mt-8 flex flex-wrap gap-3" style={{ '--i': 2 } as CSSProperties}>
          <Link to="/feed?bucket=unfamiliar" viewTransition className="btn btn-primary group !px-4 !py-2">
            {t('overview.cta')} <ArrowRight size={15} className="transition-transform duration-200 group-hover:translate-x-0.5" />
          </Link>
          <Link to="/observations?story=1" viewTransition className="btn !px-4 !py-2"><Play size={13} />{t('overview.demo')}</Link>
        </div>
      </div>
      <button onClick={toExplore} className="rise absolute bottom-5 left-1/2 flex -translate-x-1/2 flex-col items-center gap-0.5 rounded-md px-2 py-1 text-xs text-ink-2 transition-colors hover:text-ink-1" style={{ '--i': 6 } as CSSProperties}>
        {t('home.scroll')}<ChevronDown size={16} aria-hidden />
      </button>
    </section>
  );
}

/** Every page, in the same four groups as the header. */
function Explore() {
  const { t } = useTranslation();
  return (
    <section id="explore" aria-labelledby="explore-title" className="scroll-mt-24 pb-8 pt-10">
      <h2 id="explore-title" className="text-[1.6rem] font-semibold leading-none tracking-[-0.03em]">{t('home.explore')}</h2>
      <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {GROUPS.map((g, gi) => (
          <div key={g.label} className="card rise p-2" style={{ '--i': gi } as CSSProperties}>
            <h3 className="px-3 pb-1 pt-2 font-mono text-[11px] font-normal uppercase tracking-[0.08em] text-ink-2">{t(g.label)}</h3>
            <ul>
              {g.pages.map((p) => (
                <li key={p.to}>
                  <Link to={p.to} viewTransition className="press group flex items-start gap-3 rounded-lg p-3 hover:bg-mist">
                    <p.icon size={18} className="mt-0.5 shrink-0 text-brand-700" aria-hidden />
                    <span className="min-w-0 flex-1">
                      <span className="block font-medium">{t(p.label)}</span>
                      <span className="mt-0.5 block text-ink-2">{t(p.blurb)}</span>
                    </span>
                    <ArrowRight size={15} className="mt-1 shrink-0 text-axis transition-all duration-200 group-hover:translate-x-0.5 group-hover:text-ink-1" aria-hidden />
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}
