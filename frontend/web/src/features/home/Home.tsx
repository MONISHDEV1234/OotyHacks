import { ArrowRight, Pause, Play } from 'lucide-react';
import { useState, type CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { GROUPS, type PageGroup } from '@/app/pages';
import { BucketBadge } from '@/components/evidence/badges';
import { ReadPhoto, ReadSound } from '@/components/evidence/Scan';
import { HEADING } from '@/components/ui/layout';
import { Query } from '@/components/ui/states';
import { BUCKET, BUCKETS } from '@/lib/buckets';
import { count, pct } from '@/lib/format';
import { useAllObservations, useApi, useCountUp, useSeen } from '@/lib/hooks';
import { usePlayer } from '@/lib/player';
import type { Bucket, Health, Metrics, Observation, ObservationSummary } from '@/lib/types';
import EXAMPLES from './examples.json';
import { examplePhotos, type Photo } from './photos';
import { PREVIEWS } from './previews';

const NEXT = 'transition-transform duration-200 group-hover:translate-x-0.5';

/** The landing page: the hologram forest (Backdrop) behind a short headline, then what an answer looks like, how often it is right, and every page. */
export default function Home() {
  const all = useAllObservations();
  return (
    <>
      <Query q={all} fallback={<Hero />}>{(rows) => <><Hero rows={rows} /><Answers rows={rows} /></>}</Query>
      <Proof />
      <Explore />
    </>
  );
}

function Hero({ rows }: { rows?: ObservationSummary[] }) {
  const { t } = useTranslation();
  const n = (b: Bucket) => rows?.filter((r) => r.bucket === b).length ?? 0;
  return (
    <section className="grid min-h-[calc(100svh-7.5rem)] content-end pt-40">
      <h1 className="text-[clamp(3.5rem,10.1vw,10.6rem)] font-semibold leading-[.88] tracking-[-0.06em]">
        <span className="sr-only">{t('overview.title')}. {t('overview.h1', { n: count(rows?.length ?? 0) })} {t('overview.h2', { u: count(n('unfamiliar')) })}</span>
        <span aria-hidden>{t('overview.title').split(' ').map((w, i) => <span key={w}>{i > 0 && ' '}<span className="word"><span style={{ '--i': i } as CSSProperties}>{w}</span></span></span>)}</span>
      </h1>
      <div className="mt-7 flex flex-wrap items-end justify-between gap-x-12 gap-y-7">
        <p className="rise max-w-[31rem] text-[clamp(1.0625rem,1.4vw,1.3125rem)] leading-relaxed text-ink-1/85" style={{ '--i': 7 } as CSSProperties}>{t('home.lede')}</p>
        <div className="rise flex flex-wrap gap-3" style={{ '--i': 9 } as CSSProperties}>
          <Link to="/feed?bucket=unfamiliar" viewTransition className="btn btn-primary btn-lg group">{t('overview.cta')}<ArrowRight size={17} className={NEXT} aria-hidden /></Link>
          <Link to="/observations?story=1" viewTransition className="btn btn-lg"><Play size={15} aria-hidden />{t('overview.demo')}</Link>
        </div>
      </div>
      <Sorted counts={BUCKETS.map((b) => [b, n(b)])} />
    </section>
  );
}

/** Every recording, sorted: one bar in the true proportions, with each answer named under its part. */
function Sorted({ counts }: { counts: [Bucket, number][] }) {
  const { t } = useTranslation();
  const [on, setOn] = useState<Bucket | null>(null);
  const total = counts.reduce((a, [, n]) => a + n, 0);
  // on wide screens names sit under their own part while every part is wide enough for one, else in four equal columns
  const wide = total > 0 && counts.every(([, n]) => n / total > 0.1);
  const cols = { '--cols': wide ? counts.map(([, n]) => `${n}fr`).join(' ') : 'repeat(4, 1fr)' } as CSSProperties;
  const dim = (b: Bucket) => `transition-opacity duration-300 ${on && on !== b ? 'opacity-35' : ''}`;
  return (
    <nav aria-label={t('home.sorted')} className={`mt-12 transition-opacity duration-500 ${total ? '' : 'opacity-0'}`} onMouseLeave={() => setOn(null)}>
      <div className="flex h-1.5 gap-[3px]" aria-hidden>
        {counts.filter(([, n]) => n).map(([b, n], i) => <span key={b} className={`grow-x h-full rounded-full ${dim(b)}`} style={{ flexGrow: n, background: BUCKET[b].light, '--i': i * 5 + 12 } as CSSProperties} />)}
      </div>
      <ul className="mt-4 grid grid-cols-2 gap-x-[3px] gap-y-4 md:grid-cols-4 xl:grid-cols-[var(--cols)]" style={cols}>
        {counts.map(([b, n], i) => (
          <li key={b} className={`rise ${dim(b)}`} style={{ '--i': i * 2 + 12 } as CSSProperties}>
            <Link to={`/feed?bucket=${b}`} viewTransition onMouseEnter={() => setOn(b)} onFocus={() => setOn(b)} onBlur={() => setOn(null)} className="press inline-flex items-baseline gap-2.5 rounded-md">
              <span className="text-2xl font-semibold tracking-[-0.03em] tabular-nums">{count(n)}</span>
              <span className="text-ink-2">{t(BUCKET[b].labelKey)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** One result of each kind, read in turn: scan, find, answer. */
function Answers({ rows }: { rows: ObservationSummary[] }) {
  const { t } = useTranslation();
  const picks = BUCKETS.map((b) => rows.find((r) => r.id === EXAMPLES[b]) ?? rows.find((r) => r.bucket === b)).filter((r) => !!r);
  return (
    <section id="answers" aria-labelledby="answers-title" className="scroll-mt-24 pt-24">
      <header className="flex flex-wrap items-end justify-between gap-x-10 gap-y-5">
        <div>
          <h2 id="answers-title" className={HEADING}>{t('home.answers.title')}</h2>
          <p className="mt-3 max-w-2xl text-[1.0625rem] text-ink-2">{t('home.answers.sub')}</p>
        </div>
        <Link to="/analyze" viewTransition className="btn btn-lg group">{t('home.answers.try')}<ArrowRight size={16} className={NEXT} aria-hidden /></Link>
      </header>
      <ol className="mt-8 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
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
    <li ref={ref} data-wait={!seen || !o || undefined} className="card card-live group/card rise relative flex flex-col overflow-hidden" style={{ '--i': i, '--d': `${0.2 + i * 0.3}s` } as CSSProperties}>
      <div className="relative aspect-[4/3] overflow-hidden bg-media">
        <div className="absolute inset-0 transition-transform duration-700 ease-out-soft group-hover/card:scale-[1.035]">
          {photos.length ? <ExamplePhotos photos={photos} /> : o?.image ? <ReadPhoto image={o.image} /> : o?.audio ? <ReadSound audio={o.audio} at={at} /> : null}
        </div>
        {photos.length > 0 && <Credits photos={photos} />}
      </div>
      <div className="flex flex-1 flex-col items-start p-5">
        <span className="stamp after-read inline-block"><BucketBadge bucket={bucket} /></span>
        <h3 className="rise after-read mt-3.5 text-[1.375rem] font-semibold leading-[1.15] tracking-[-0.025em]" style={{ '--i': 1 } as CSSProperties}>
          <Link to={`/obs/${id}`} viewTransition className="cover-link">{bucket === 'known' && top ? top.species.common : t(`headline.${bucket}`)}</Link>
        </h3>
        <p className="rise after-read mt-2 text-ink-2" style={{ '--i': 2 } as CSSProperties}>{line}</p>
        <div className="mt-auto flex w-full items-center justify-between gap-3 pt-5">
          {url ? (
            <button className="btn btn-primary relative z-10" onClick={() => void toggle(url, id)}>
              {playing ? <Pause size={15} aria-hidden /> : <Play size={15} aria-hidden />}{playing ? t('player.pause') : t('player.play')}
            </button>
          ) : <span />}
          <span className="flex items-center gap-1.5 text-ink-2 transition-colors group-hover/card:text-ink-1" aria-hidden>{t('sites.open')}<ArrowRight size={15} className="transition-transform duration-200 group-hover/card:translate-x-0.5" /></span>
        </div>
      </div>
    </li>
  );
}

/** Real photos beside each other. */
function ExamplePhotos({ photos }: { photos: Photo[] }) {
  return (
    <>
      <span className="absolute inset-0 flex gap-0.5">
        {photos.map((p) => <img key={p.src} src={p.src} alt={p.alt} className="h-full min-w-0 flex-1 object-cover" style={{ objectPosition: p.focus }} />)}
      </span>
      <span className="scan scan-cover scan-y" aria-hidden />
    </>
  );
}

/** Whose photos these are, and that they only illustrate the answer. */
function Credits({ photos }: { photos: Photo[] }) {
  const { t } = useTranslation();
  return (
    <p className="absolute inset-x-0 bottom-0 bg-linear-to-t from-plane/85 to-transparent px-4 pb-2.5 pt-10 text-xs leading-relaxed text-ink-1/80">
      {t('home.answers.example')}: {photos.map((p, i) => <span key={p.page}>{i > 0 && ' · '}<a href={p.page} target="_blank" rel="noreferrer" className="relative z-10 hover:text-ink-1 hover:underline">{p.by}, {p.licence}</a></span>)}
    </p>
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
    <section ref={ref} data-wait={!seen || undefined} aria-label={t('home.proof.title')} className="rise mt-16 grid gap-x-12 gap-y-8 border-y border-hairline py-9 md:grid-cols-2 xl:grid-cols-[repeat(3,1fr)_auto]">
      {facts.map(([k, v]) => <Fact key={k} value={v} label={t(`home.proof.${k}`)} run={seen} />)}
      <Link to="/trust" viewTransition className="btn btn-lg group self-center justify-self-start">
        {t('home.proof.link')}<ArrowRight size={16} className={NEXT} aria-hidden />
      </Link>
    </section>
  );
}

function Fact({ value, label, run }: { value: number; label: string; run: boolean }) {
  const shown = useCountUp(value, 1200, run);
  return (
    <p>
      <span className="block text-[3.25rem] font-semibold leading-none tracking-[-0.05em] tabular-nums">{pct(shown)}</span>
      <span className="mt-3 block max-w-[24ch] leading-snug text-ink-2">{label}</span>
    </p>
  );
}

/** Every page, in the same four groups as the header, each under a small picture drawn from its own data. */
function Explore() {
  const { t } = useTranslation();
  return (
    <section id="explore" aria-labelledby="explore-title" className="scroll-mt-24 pb-10 pt-24">
      <h2 id="explore-title" className={HEADING}>{t('home.explore')}</h2>
      <div className="mt-8 grid gap-4 lg:grid-cols-2">
        {GROUPS.map((g, i) => <Group key={g.label} g={g} i={i % 2} />)}
      </div>
    </section>
  );
}

function Group({ g, i }: { g: PageGroup; i: number }) {
  const { t } = useTranslation();
  const [ref, seen] = useSeen<HTMLDivElement>();
  const key = g.label.split('.').at(-1)!, Preview = PREVIEWS[key];
  return (
    <article ref={ref} data-wait={!seen || undefined} className="card rise flex flex-col overflow-hidden" style={{ '--i': i * 2 } as CSSProperties}>
      <div className="relative h-52 border-b border-hairline bg-plane/45">{seen && Preview && <Preview />}</div>
      <div className="flex flex-1 flex-col p-6">
        <h3 className="text-[1.375rem] font-semibold leading-tight tracking-[-0.025em]">{t(g.label)}</h3>
        <p className="mt-1 text-ink-2">{t(`home.about.${key}`)}</p>
        <ul className="-mx-2.5 mt-4 grid gap-x-2 sm:grid-cols-2">
          {g.pages.map((p) => (
            <li key={p.to}>
              <Link to={p.to} viewTransition title={t(p.blurb)} className="press group flex items-center gap-3 rounded-[10px] p-2.5 font-medium hover:bg-surface-3">
                <p.icon size={18} className="shrink-0 text-brand-700" aria-hidden />
                <span className="min-w-0 flex-1 truncate">{t(p.label)}</span>
                <ArrowRight size={16} className="shrink-0 -translate-x-1 text-ink-2 opacity-0 transition-all duration-200 group-hover:translate-x-0 group-hover:opacity-100 group-focus-visible:translate-x-0 group-focus-visible:opacity-100" aria-hidden />
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </article>
  );
}
