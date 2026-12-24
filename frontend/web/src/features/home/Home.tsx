import { ArrowRight, ChevronDown, Pause, Play } from 'lucide-react';
import type { CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { GROUPS } from '@/app/pages';
import { BucketBadge } from '@/components/evidence/badges';
import { ReadPhoto, ReadSound } from '@/components/evidence/Scan';
import { Query, Skeleton } from '@/components/ui/states';
import { BUCKETS } from '@/lib/buckets';
import { count, pct } from '@/lib/format';
import { reducedMotion, useAllObservations, useApi, useCountUp, useSeen } from '@/lib/hooks';
import { usePlayer } from '@/lib/player';
import type { Bucket, Health, Metrics, Observation, ObservationSummary } from '@/lib/types';
import EXAMPLES from './examples.json';
import { examplePhotos, type Photo } from './photos';

/** The landing page: the hologram forest (Backdrop) behind a short headline, then what an answer looks like, how often it is right, and every page. */
export default function Home() {
  const all = useAllObservations();
  const fallback = <div className="grid min-h-[calc(100vh-4rem)] items-end pb-14"><Skeleton className="h-28 max-w-xl" /></div>;
  return (
    <>
      <Query q={all} fallback={fallback}>{(rows) => <><Hero rows={rows} /><Answers rows={rows} /></>}</Query>
      <Proof />
      <Explore />
    </>
  );
}

function Hero({ rows }: { rows: ObservationSummary[] }) {
  const { t } = useTranslation();
  const unfamiliar = rows.filter((r) => r.bucket === 'unfamiliar').length;
  const next = () => document.getElementById('answers')?.scrollIntoView({ behavior: reducedMotion() ? 'auto' : 'smooth' });
  return (
    <section className="relative -mx-5 grid min-h-[calc(100vh-4rem)] items-end px-5 pb-14">
      {/* a scrim keeps the headline readable over the forest; on wide screens it starts at the window edge, not the column */}
      <div aria-hidden className="pointer-events-none absolute inset-y-0 left-0 w-full bg-linear-to-tr from-plane/90 via-plane/30 to-transparent lg:left-[calc(50%-50vw)] lg:w-[55vw]" />
      <div className="relative">
        <h1 className="text-[clamp(2.2rem,4vw,3.6rem)] font-semibold leading-none tracking-[-0.045em]">
          <span className="sr-only">{t('overview.title')}. {t('overview.h1', { n: count(rows.length) })} {t('overview.h2', { u: count(unfamiliar) })}</span>
          <span aria-hidden>{t('overview.title').split(' ').map((w, i) => <span key={w}>{i > 0 && ' '}<span className="word"><span style={{ '--i': i } as CSSProperties}>{w}</span></span></span>)}</span>
        </h1>
        <p className="rise mt-5 max-w-[34rem] text-[17px] leading-relaxed text-ink-1/85" style={{ '--i': 7 } as CSSProperties}>{t('home.lede')}</p>
        <div className="rise mt-7 flex flex-wrap gap-3" style={{ '--i': 9 } as CSSProperties}>
          <Link to="/feed?bucket=unfamiliar" viewTransition className="btn btn-primary group !px-4 !py-2">
            {t('overview.cta')} <ArrowRight size={15} className="transition-transform duration-200 group-hover:translate-x-0.5" />
          </Link>
          <Link to="/observations?story=1" viewTransition className="btn !px-4 !py-2"><Play size={13} />{t('overview.demo')}</Link>
        </div>
      </div>
      <button onClick={next} className="rise absolute bottom-5 left-1/2 flex -translate-x-1/2 flex-col items-center gap-0.5 rounded-md px-2 py-1 text-xs text-ink-2 transition-colors hover:text-ink-1" style={{ '--i': 14 } as CSSProperties}>
        {t('home.scroll')}<ChevronDown size={16} aria-hidden />
      </button>
    </section>
  );
}

/** One result of each kind, read in turn: scan, find, answer. */
function Answers({ rows }: { rows: ObservationSummary[] }) {
  const { t } = useTranslation();
  const picks = BUCKETS.map((b) => rows.find((r) => r.id === EXAMPLES[b]) ?? rows.find((r) => r.bucket === b)).filter((r) => !!r);
  return (
    <section id="answers" aria-labelledby="answers-title" className="scroll-mt-24 pt-14">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 id="answers-title" className="text-[1.6rem] font-semibold leading-none tracking-[-0.03em]">{t('home.answers.title')}</h2>
          <p className="mt-2.5 max-w-xl text-[15px] text-ink-2">{t('home.answers.sub')}</p>
        </div>
        <Link to="/analyze" viewTransition className="btn group !px-4 !py-2">{t('home.answers.try')}<ArrowRight size={15} className="transition-transform duration-200 group-hover:translate-x-0.5" aria-hidden /></Link>
      </header>
      <ol className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {picks.map((r, i) => <Answer key={r.id} id={r.id} bucket={r.bucket} i={i} />)}
      </ol>
    </section>
  );
}

function Answer({ id, bucket, i }: { id: string; bucket: Bucket; i: number }) {
  const { t } = useTranslation();
  const [ref, seen] = useSeen<HTMLLIElement>(0.3);
  const o = useApi<Observation>(`/observations/${id}`).data;
  const sample = useApi<Health>('/health').data?.store === 'fixtures' || import.meta.env.VITE_MOCKS === '1';
  const photos = o && sample ? examplePhotos(o) : [];
  const url = o?.audio?.clip_url;
  const mine = usePlayer((s) => !!url && s.url === url);
  const playing = usePlayer((s) => mine && s.playing);
  const at = usePlayer((s) => (mine && (s.playing || s.time > 0) ? s.time : null));
  const toggle = usePlayer((s) => s.toggle);
  const f = o?.fusion, top = f?.top[0];
  const line = !f ? '' : bucket === 'known' && top ? t('home.answers.known', { p: pct(top.p) })
    : bucket === 'unfamiliar' && f.closest_known ? t('home.answers.unfamiliar', { name: f.closest_known.species.common })
      : bucket === 'ambiguous' && f.top[1] ? t('home.answers.ambiguous', { a: top!.species.common, b: f.top[1].species.common }) : t(`reason.${f.reason}`);
  return (
    <li ref={ref} data-wait={!seen || !o || undefined} className="card card-solid card-live rise relative flex flex-col overflow-hidden" style={{ '--i': i, '--d': `${0.25 + i * 0.4}s` } as CSSProperties}>
      <div className="relative aspect-[8/5] overflow-hidden bg-media">
        {photos.length ? <ExamplePhotos photos={photos} /> : o?.image ? <ReadPhoto image={o.image} /> : o?.audio ? <ReadSound audio={o.audio} at={at} /> : null}
        {url && (
          <button className="btn btn-primary absolute bottom-3 left-3 z-10" onClick={() => void toggle(url, id)}>
            {playing ? <Pause size={14} aria-hidden /> : <Play size={14} aria-hidden />}{playing ? t('player.pause') : t('player.play')}
          </button>
        )}
      </div>
      <div className="flex flex-1 flex-col items-start gap-2 p-4">
        <span className="stamp after-read inline-block"><BucketBadge bucket={bucket} /></span>
        <h3 className="rise after-read text-lg font-semibold leading-tight tracking-[-0.02em]" style={{ '--i': 1 } as CSSProperties}>
          <Link to={`/obs/${id}`} viewTransition className="cover-link">{bucket === 'known' && top ? top.species.common : t(`headline.${bucket}`)}</Link>
        </h3>
        <p className="rise after-read text-ink-2" style={{ '--i': 2 } as CSSProperties}>{line}</p>
      </div>
    </li>
  );
}

/** Real photos beside each other, with their credits. */
function ExamplePhotos({ photos }: { photos: Photo[] }) {
  const { t } = useTranslation();
  return (
    <>
      <span className="absolute inset-0 flex gap-px">
        {photos.map((p) => <img key={p.src} src={p.src} alt={p.alt} className="h-full min-w-0 flex-1 object-cover" />)}
      </span>
      <span className="scan scan-cover scan-y" aria-hidden />
      <span className="absolute right-2 top-2 z-10 rounded-md bg-plane/75 px-2 py-0.5 text-right text-[11px] leading-snug text-ink-1">
        {t('home.answers.example')}
        {photos.map((p) => <a key={p.page} href={p.page} target="_blank" rel="noreferrer" className="block text-ink-2 hover:text-ink-1 hover:underline">{p.by}, {p.licence}</a>)}
      </span>
    </>
  );
}

/** Three measured results, from the same report as the Trust page. */
function Proof() {
  const { t } = useTranslation();
  const models = useApi<Metrics>('/metrics').data?.models;
  const [ref, seen] = useSeen<HTMLElement>();
  const score = (model: string, key: string) => models?.find((m) => m.id === model)?.scores.find((s) => s.key === key)?.value;
  const facts = ([['named', score('photo', 'right_when_named')], ['unknown', score('photo', 'unknown_named')], ['ghost', score('ghost', 'presence_right')]] as const)
    .filter((f): f is [typeof f[0], number] => f[1] !== undefined);
  if (facts.length < 3) return null;
  return (
    <section ref={ref} data-wait={!seen || undefined} aria-label={t('home.proof.title')} className="card card-solid rise mt-4 flex flex-wrap items-center gap-y-2 divide-hairline px-1 lg:divide-x">
      {facts.map(([k, v]) => <Fact key={k} value={v} label={t(`home.proof.${k}`)} run={seen} />)}
      <Link to="/trust" viewTransition className="press group flex items-center gap-1.5 px-6 py-5 font-medium hover:text-brand-300">
        {t('home.proof.link')}<ArrowRight size={15} className="transition-transform duration-200 group-hover:translate-x-0.5" aria-hidden />
      </Link>
    </section>
  );
}

function Fact({ value, label, run }: { value: number; label: string; run: boolean }) {
  const shown = useCountUp(value, 1200, run);
  return (
    <p className="flex min-w-[17rem] flex-1 items-center gap-4 px-6 py-5">
      <span className="text-[2rem] font-semibold leading-none tracking-[-0.04em] tabular-nums">{pct(shown)}</span>
      <span className="leading-snug text-ink-2">{label}</span>
    </p>
  );
}

/** Every page, in the same four groups as the header. */
function Explore() {
  const { t } = useTranslation();
  const [ref, seen] = useSeen<HTMLDivElement>();
  return (
    <section id="explore" aria-labelledby="explore-title" className="scroll-mt-24 pb-8 pt-14">
      <h2 id="explore-title" className="text-[1.6rem] font-semibold leading-none tracking-[-0.03em]">{t('home.explore')}</h2>
      <div ref={ref} data-wait={!seen || undefined} className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {GROUPS.map((g, gi) => (
          <div key={g.label} className="card card-solid rise p-2" style={{ '--i': gi } as CSSProperties}>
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
