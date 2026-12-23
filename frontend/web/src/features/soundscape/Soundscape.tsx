import { Pause, Play, X } from 'lucide-react';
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
import type { Detection, Soundscape as Data } from '@/lib/types';

const PX = 24; // timeline pixels per second

export default function Soundscape() {
  const { id } = useParams();
  const { t } = useTranslation();
  const list = useApi<Data[]>('/soundscapes');
  return (
    <div>
      <PageTitle tag={t('sound.tag')} title={t('nav.soundscapes')} sub={t('sound.sub')} />
      <Query q={list}>{(all) => {
        const current = id ?? all[0]?.id;
        if (!current) return <EmptyState title={t('sound.empty')} />;
        return (
          <>
            <div className="mb-3 flex flex-wrap gap-2">
              {all.map((s) => <Link key={s.id} to={`/soundscape/${s.id}`} viewTransition className={`btn ${s.id === current ? 'btn-on' : ''}`}>{siteName(s.site_id)} · {date(s.start)}</Link>)}
            </div>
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
  const shown = now ?? last.current;
  const subject = useMemo(() => (shown ? subjectFor(shown.bucket, BUCKET[shown.bucket].light, shown.species) : null), [shown]);

  return (
    <div className="space-y-3">
      <section className="card overflow-hidden">
        <AnimalStage subject={subject} urls={[s.clip_url]} className="h-[340px]">
          <div className="absolute left-5 top-4">
            {shown ? <StageCaption bucket={shown.bucket} species={shown.species} subject={subject} /> : <p className="text-ink-2">{t('stage.idle')}</p>}
            {now && <p className="mt-2 flex items-center gap-1.5 text-xs text-brand-700"><span className="size-1.5 animate-pulse rounded-full bg-brand-700" />{t('stage.now')} · {now.t0.toFixed(1)}–{now.t1.toFixed(1)} s</p>}
          </div>
        </AnimalStage>
      </section>
      <Card tag={`${time(s.start)} IST · ${duration(s.duration_s)}`} title={`${siteName(s.site_id)} · ${date(s.start)}`}
        aside={<button className="btn btn-primary" onClick={() => void p.toggle(s.clip_url, s.id)}>{mine && p.playing ? <Pause size={14} /> : <Play size={14} />}{mine && p.playing ? t('player.pause') : t('player.play')}</button>}>
        <div className="flex gap-2">
          <div className="w-40 shrink-0">
            <div style={{ height: H }} />
            {lanes.map(([key, d]) => (
              <div key={key} className="flex h-7 items-center gap-1.5 truncate text-xs">
                <span className="size-2 shrink-0 rounded-full" style={{ background: BUCKET[d.bucket].light }} />
                <span className="truncate">{d.bucket === 'known' ? d.species?.common : t(BUCKET[d.bucket].labelKey)}</span>
              </div>
            ))}
          </div>
          <div ref={scroller} className="min-w-0 flex-1 overflow-x-auto" onScroll={(e) => setView({ left: e.currentTarget.scrollLeft, width: e.currentTarget.clientWidth })}>
            <div className="relative" style={{ width: W }}>
              <div className="flex bg-media" style={{ height: H }} onClick={(e) => seek((e.clientX - e.currentTarget.getBoundingClientRect().left) / PX)}>
                {s.tiles.map((tile) => <img key={tile.url} src={tile.url} alt="" loading="lazy" className="h-full" style={{ width: (tile.t1 - tile.t0) * PX }} />)}
              </div>
              {lanes.map(([key]) => (
                <div key={key} className="relative h-7 border-b border-hairline">
                  {s.detections.filter((d) => laneOf(d) === key).map((d) => (
                    <button key={d.t0} className={`grow-x absolute top-1.5 h-4 rounded-sm transition-transform hover:scale-y-125 ${picked === d ? 'ring-2 ring-ink-1' : ''}`}
                      style={{ left: d.t0 * PX, width: Math.max(5, (d.t1 - d.t0) * PX), background: BUCKET[d.bucket].light }}
                      title={`${t(BUCKET[d.bucket].labelKey)} · ${d.t0.toFixed(1)}s · ${pct(d.p)}`} aria-label={`${t(BUCKET[d.bucket].labelKey)} ${d.t0.toFixed(1)}s`} onClick={() => pick(d)} />
                  ))}
                </div>
              ))}
              {picked?.f0 !== undefined && picked.f1 !== undefined && (
                <span className="pointer-events-none absolute border-2 border-light" style={{ left: picked.t0 * PX, width: (picked.t1 - picked.t0) * PX, top: freqToY(picked.f1, s.spec_meta) * 0.75, height: (freqToY(picked.f0, s.spec_meta) - freqToY(picked.f1, s.spec_meta)) * 0.75 }} />
              )}
              {mine && <span className="pointer-events-none absolute inset-y-0 w-px bg-light" style={{ left: p.time * PX }} />}
            </div>
          </div>
        </div>
        {/* minimap: the whole recording at a glance */}
        <button className="relative mt-3 ml-42 block h-9 w-[calc(100%-10.5rem)] overflow-hidden rounded-control border border-hairline bg-plane" aria-label={t('sound.minimap')}
          onClick={(e) => { const b = e.currentTarget.getBoundingClientRect(); scroller.current?.scrollTo({ left: ((e.clientX - b.left) / b.width) * W - view.width / 2, behavior: 'smooth' }); }}>
          {s.detections.map((d, i) => <span key={i} className="absolute w-px" style={{ left: `${(d.t0 / s.duration_s) * 100}%`, top: `${lanes.findIndex(([k]) => k === laneOf(d)) * (100 / lanes.length)}%`, height: `${100 / lanes.length}%`, width: `${Math.max(0.3, ((d.t1 - d.t0) / s.duration_s) * 100)}%`, background: BUCKET[d.bucket].light }} />)}
          <span className="absolute inset-y-0 border-x-2 border-brand-900 bg-brand-900/10" style={{ left: `${(view.left / W) * 100}%`, width: `${Math.min(100, (view.width / W) * 100)}%` }} />
          {mine && <span className="absolute inset-y-0 w-px bg-media" style={{ left: `${(p.time / s.duration_s) * 100}%` }} />}
        </button>
      </Card>
      {picked && (
        <div className="card rise flex flex-wrap items-center gap-3 p-3">
          <BucketBadge bucket={picked.bucket} />
          <span className="font-medium">{picked.bucket === 'known' ? picked.species?.common : t(`headline.${picked.bucket}`)}</span>
          <span className="font-mono text-xs text-ink-2">{picked.t0.toFixed(1)}–{picked.t1.toFixed(1)} s · {pct(picked.p)}</span>
          {picked.obs_id && <Link className="btn" to={`/obs/${picked.obs_id}`} viewTransition>{t('discover.open')} →</Link>}
          <button className="ml-auto" onClick={() => setPicked(null)} aria-label={t('player.close')}><X size={14} /></button>
        </div>
      )}
    </div>
  );
}
