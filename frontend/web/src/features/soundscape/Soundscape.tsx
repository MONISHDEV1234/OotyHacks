import { ArrowRight, Pause, Play, X } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import { BucketBadge } from '@/components/evidence/badges';
import { Card, PageTitle } from '@/components/ui/layout';
import { EmptyState, Query, Skeleton } from '@/components/ui/states';
import { BUCKET } from '@/lib/buckets';
import { date, duration, pct, siteName, time } from '@/lib/format';
import { AnimalStage, StageCaption } from '@/components/stage/AnimalStage';
import { subjectFor } from '@/three/bodyplan';
import { useApi } from '@/lib/hooks';
import { freqToY } from '@/lib/mel';
import { usePlayer } from '@/lib/player';
import type { Detection, Overview, Soundscape as Data } from '@/lib/types';

const PX = 24; // timeline pixels per second
/** 75.4 → 1:15 */
const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;

export default function Soundscape() {
  const { id } = useParams();
  const { t } = useTranslation();
  const list = useApi<Data[]>('/soundscapes');
  const names = useApi<Overview>('/overview').data?.sites;
  return (
    <div>
      <PageTitle title={t('nav.soundscapes')} sub={t('sound.sub')} />
      <Query q={list}>{(all) => {
        const current = id ?? all[0]?.id;
        if (!current) return <EmptyState title={t('sound.empty')} />;
        return (
          <>
            <nav aria-label={t('nav.soundscapes')} className="chips mb-4">
              {all.map((s) => <Link key={s.id} to={`/soundscape/${s.id}`} viewTransition aria-current={s.id === current ? 'page' : undefined} className={`btn ${s.id === current ? 'btn-on' : ''}`}>{names?.find((x) => x.id === s.site_id)?.name ?? siteName(s.site_id)}<span className="opacity-65">{date(s.start).replace(/ \d{4}$/, '')}</span></Link>)}
            </nav>
            <One key={current} id={current} />
          </>
        );
      }}</Query>
    </div>
  );
}

function One({ id }: { id: string }) {
  const q = useApi<Data>(`/soundscapes/${id}`);
  return <Query q={q} fallback={<Skeleton className="h-96" />}>{(s) => <Timeline s={s} />}</Query>;
}

const laneOf = (d: Detection) => d.species?.key ?? d.bucket;

function Timeline({ s }: { s: Data }) {
  const { t } = useTranslation();
  const p = usePlayer();
  const scroller = useRef<HTMLDivElement>(null);
  const [view, setView] = useState({ left: 0, width: 1000 });
  const [picked, setPicked] = useState<Detection | null>(null);
  const mine = p.url === s.clip_url;
  const W = s.duration_s * PX, H = s.spec_meta.height_px * 0.75;
  const lanes = [...new Map(s.detections.map((d) => [laneOf(d), d])).entries()];

  useEffect(() => () => usePlayer.getState().stop(), []);
  // keep the playhead in view
  useEffect(() => {
    const el = scroller.current;
    if (!el || !mine || !p.playing) return;
    const x = p.time * PX;
    if (x < el.scrollLeft || x > el.scrollLeft + el.clientWidth - 80) el.scrollLeft = x - 80;
  }, [mine, p.time, p.playing]);

  const seek = (at: number) => { if (mine) { p.seek(at); if (!p.playing) void p.toggle(s.clip_url, s.id); } else void p.play(s.clip_url, s.id, at); };
  const pick = (d: Detection) => {
    setPicked(d);
    scroller.current?.scrollTo({ left: d.t0 * PX - 200, behavior: 'smooth' });
    seek(d.t0);
  };

  // whichever detection is under the playhead drives the stage; the last one stays until the next call
  const now = mine ? s.detections.filter((d) => p.time >= d.t0 && p.time <= d.t1).sort((a, b) => b.t0 - a.t0)[0] : undefined;
  const last = useRef<Detection | undefined>(undefined);
  if (now) last.current = now;
  // before anything has played, the stage shows who calls first
  const first = s.detections.find((d) => d.bucket === 'known') ?? s.detections[0];
  const shown = now ?? last.current ?? first, waiting = !now && !last.current;
  const subject = useMemo(() => (shown ? subjectFor(shown.bucket, BUCKET[shown.bucket].light, shown.species) : null), [shown]);

  return (
    <div className="space-y-4">
      <section className="card overflow-hidden">
        <AnimalStage subject={subject} urls={[s.clip_url]} className="h-[380px]">
          <div className="absolute left-6 top-6">
            {shown ? <StageCaption bucket={shown.bucket} species={shown.species} subject={subject} /> : <p className="text-ink-2">{t('stage.idle')}</p>}
            {now ? <p className="mt-3 flex items-center gap-2 text-brand-300"><span className="size-2 animate-pulse rounded-full bg-brand-700" />{t('stage.now')}</p>
              : waiting && shown && <p className="mt-3 text-ink-2">{t('sound.first', { at: clock(shown.t0) })}</p>}
          </div>
          <button className="btn btn-primary btn-lg absolute bottom-6 left-6" onClick={() => void p.toggle(s.clip_url, s.id)}>{mine && p.playing ? <Pause size={17} aria-hidden /> : <Play size={17} aria-hidden />}{mine && p.playing ? t('player.pause') : t('player.play')}</button>
        </AnimalStage>
      </section>
      <Card title={t('sound.timeline')} sub={t('sound.how')} aside={<span className="text-ink-2">{date(s.start)}, {time(s.start)} IST · {duration(s.duration_s)}</span>}>
        <div className="flex gap-2 [--lane:6.5rem] sm:[--lane:10rem]">
          <div className="w-(--lane) shrink-0">
            <div style={{ height: H + 24 }} />
            {lanes.map(([key, d]) => (
              <div key={key} className="flex h-8 items-center gap-2 truncate text-[13px]">
                <span className="size-2.5 shrink-0 rounded-full" style={{ background: BUCKET[d.bucket].light }} />
                <span className="truncate">{d.bucket === 'known' ? d.species?.common : t(BUCKET[d.bucket].labelKey)}</span>
              </div>
            ))}
          </div>
          <div ref={scroller} className="min-w-0 flex-1 overflow-x-auto" onScroll={(e) => setView({ left: e.currentTarget.scrollLeft, width: e.currentTarget.clientWidth })}>
            <div className="relative" style={{ width: W }}>
              <div className="relative h-6 text-xs text-ink-3" aria-hidden>
                {Array.from({ length: Math.floor(s.duration_s / 10) + 1 }, (_, i) => <span key={i} className="absolute top-0 border-l border-axis pl-1.5 leading-4" style={{ left: i * 10 * PX }}>{clock(i * 10)}</span>)}
              </div>
              <div className="flex cursor-pointer overflow-hidden rounded-[10px] bg-media" style={{ height: H }} onClick={(e) => seek((e.clientX - e.currentTarget.getBoundingClientRect().left) / PX)}>
                {s.tiles.map((tile) => <img key={tile.url} src={tile.url} alt="" loading="lazy" className="h-full" style={{ width: (tile.t1 - tile.t0) * PX }} />)}
              </div>
              {lanes.map(([key]) => (
                <div key={key} className="relative h-8 border-b border-hairline">
                  {s.detections.filter((d) => laneOf(d) === key).map((d) => (
                    <button key={d.t0} className={`grow-x absolute top-2 h-4 rounded-[5px] transition-[transform,filter] hover:scale-y-125 hover:brightness-110 ${picked === d ? 'ring-2 ring-ink-1' : ''}`}
                      style={{ left: d.t0 * PX, width: Math.max(5, (d.t1 - d.t0) * PX), background: BUCKET[d.bucket].light }}
                      title={`${t(BUCKET[d.bucket].labelKey)} · ${d.t0.toFixed(1)}s · ${pct(d.p)}`} aria-label={`${t(BUCKET[d.bucket].labelKey)} ${d.t0.toFixed(1)}s`} onClick={() => pick(d)} />
                  ))}
                </div>
              ))}
              {picked?.f0 !== undefined && picked.f1 !== undefined && (
                <span className="pointer-events-none absolute rounded-[4px] border-2 border-light" style={{ left: picked.t0 * PX, width: (picked.t1 - picked.t0) * PX, top: 24 + freqToY(picked.f1, s.spec_meta) * 0.75, height: (freqToY(picked.f0, s.spec_meta) - freqToY(picked.f1, s.spec_meta)) * 0.75 }} />
              )}
              {mine && <span className="pointer-events-none absolute bottom-0 top-5 w-0.5 rounded-full bg-light" style={{ left: p.time * PX }} />}
            </div>
          </div>
        </div>
        {/* minimap: the whole recording at a glance */}
        <button className="relative mt-4 block h-10 w-full sm:ml-42 sm:w-[calc(100%-10.5rem)] overflow-hidden rounded-control border border-hairline bg-plane" aria-label={t('sound.minimap')}
          onClick={(e) => { const b = e.currentTarget.getBoundingClientRect(); scroller.current?.scrollTo({ left: ((e.clientX - b.left) / b.width) * W - view.width / 2, behavior: 'smooth' }); }}>
          {s.detections.map((d, i) => <span key={i} className="absolute w-px" style={{ left: `${(d.t0 / s.duration_s) * 100}%`, top: `${lanes.findIndex(([k]) => k === laneOf(d)) * (100 / lanes.length)}%`, height: `${100 / lanes.length}%`, width: `${Math.max(0.3, ((d.t1 - d.t0) / s.duration_s) * 100)}%`, background: BUCKET[d.bucket].light }} />)}
          <span className="absolute inset-y-0 rounded-[9px] border-2 border-brand-700 bg-brand-700/10" style={{ left: `${(view.left / W) * 100}%`, width: `${Math.min(100, (view.width / W) * 100)}%` }} />
          {mine && <span className="absolute inset-y-0 w-0.5 bg-light" style={{ left: `${(p.time / s.duration_s) * 100}%` }} />}
        </button>
      </Card>
      {picked && (
        <div className="pop rise sticky bottom-5 z-20 flex flex-wrap items-center gap-x-5 gap-y-3 p-4 pl-5">
          <BucketBadge bucket={picked.bucket} />
          <span className="text-lg font-semibold tracking-[-0.02em]">{picked.bucket === 'known' ? picked.species?.common : t(`headline.${picked.bucket}`)}</span>
          <span className="text-ink-2">{clock(picked.t0)}–{clock(picked.t1)} · {pct(picked.p)}</span>
          <span className="ml-auto flex items-center gap-2">
            {picked.obs_id && <Link className="btn" to={`/obs/${picked.obs_id}`} viewTransition>{t('discover.open')}<ArrowRight size={15} aria-hidden /></Link>}
            <button className="btn btn-quiet btn-icon" onClick={() => setPicked(null)} aria-label={t('player.close')}><X size={16} /></button>
          </span>
        </div>
      )}
    </div>
  );
}
