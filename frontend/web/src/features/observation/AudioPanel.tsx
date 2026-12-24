import { CloudRain, Gauge, Pause, Play, Repeat, Sparkles, Wind } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';
import WaveSurfer from 'wavesurfer.js';
import { SpectrogramView } from '@/components/evidence/SpectrogramView';
import { api } from '@/lib/api';
import { INK } from '@/lib/buckets';
import { pct } from '@/lib/format';
import { audio as element, usePlayer } from '@/lib/player';
import type { AudioEvidence } from '@/lib/types';

export function AudioPanel({ a, id, highlight, onHighlight }: { a: AudioEvidence; id: string; highlight: number | null; onHighlight: (i: number) => void }) {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const isolated = params.get('audio') === 'isolated' && !!a.isolated_url;
  const [attr, setAttr] = useState(false);
  const url = isolated ? a.isolated_url! : a.clip_url;
  const p = usePlayer();
  const mine = p.url === url;
  const wave = useRef<HTMLDivElement>(null);
  const ws = useRef<WaveSurfer | null>(null);

  useEffect(() => {
    const w = WaveSurfer.create({ container: wave.current!, height: 46, waveColor: INK.axis, progressColor: INK.brand700, cursorColor: INK.ink1, barWidth: 2, barGap: 1, barRadius: 2, normalize: true });
    ws.current = w;
    void api.blob(url).then((b) => w.loadBlob(b)).catch(() => undefined);
    w.on('interaction', (time) => { const s = usePlayer.getState(); if (s.url === url) s.seek(time); else void s.play(url, id, time); });
    return () => { w.destroy(); ws.current = null; };
  }, [url, id]);

  // one playhead: the waveform follows the global player
  useEffect(() => { if (mine) ws.current?.setTime(p.time); }, [mine, p.time]);

  const autoplay = params.get('autoplay') === '1';
  useEffect(() => { void (autoplay ? usePlayer.getState().play(url, id) : usePlayer.getState().load(url, id)); }, [url, id, autoplay]);

  const region = highlight ?? 0;
  const loopRegion = () => {
    const r = a.regions[region];
    if (!r) return;
    if (p.loop) p.setLoop(null);
    else { p.setLoop([r.t0, r.t1]); void p.play(url, id, r.t0); }
  };
  const setIsolated = () => a.isolated_url && setParams((q) => { if (isolated) q.delete('audio'); else q.set('audio', 'isolated'); return q; }, { replace: true });

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.defaultPrevented || (e.target as HTMLElement).matches('input,textarea,select,button,a')) return;
      if (e.key === ' ') { e.preventDefault(); void p.toggle(url, id); }
      else if (e.key === 'l') loopRegion();
      else if (e.key === 'i') setIsolated();
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  });

  return (
    <div>
      <SpectrogramView src={a.spectrogram_url} meta={a.spec_meta} duration={a.duration_s} regions={a.regions} highlight={highlight}
        playhead={mine ? p.time : undefined} attributionSrc={attr ? a.attribution_url : undefined}
        onSeek={(time) => { const r = a.regions.findIndex((x) => time >= x.t0 && time <= x.t1); if (r >= 0) onHighlight(r); if (mine && !element.paused) p.seek(time); else void p.play(url, id, time); }} />
      <div ref={wave} className="ml-11 mt-2" />
      <div className="mt-5 flex flex-wrap items-center gap-2">
        <button className="btn btn-primary" onClick={() => void p.toggle(url, id)}>{mine && p.playing ? <Pause size={16} aria-hidden /> : <Play size={16} aria-hidden />}{mine && p.playing ? t('player.pause') : t('player.play')}</button>
        <button className={`btn ${p.loop ? 'btn-on' : ''}`} onClick={loopRegion} disabled={!a.regions.length} aria-pressed={!!p.loop}><Repeat size={16} aria-hidden />{t('audio.loop')}</button>
        <button className="btn" title={t('audio.speed')} onClick={() => p.setRate(p.rate === 1 ? 0.5 : 1)}>{p.rate}×</button>
        <span className="seg" role="group" aria-label={t('audio.signal')}>
          <button aria-pressed={!isolated} onClick={() => isolated && setIsolated()}>{t('audio.raw')}</button>
          <button aria-pressed={isolated} disabled={!a.isolated_url} onClick={() => !isolated && setIsolated()}>{t('audio.isolated')}</button>
        </span>
        {a.attribution_url && <button className={`btn ${attr ? 'btn-on' : ''}`} onClick={() => setAttr((v) => !v)} aria-pressed={attr}><Sparkles size={16} aria-hidden />{t('audio.attr')}</button>}
        <span className="ml-auto flex gap-4 text-sm text-ink-2">
          <span className="flex items-center gap-1.5" title="SNR"><Gauge size={15} aria-hidden />{Math.round(a.snr_db)} dB</span>
          <span className="flex items-center gap-1.5" title={t('audio.rain')}><CloudRain size={15} aria-hidden />{pct(a.rain_energy)}</span>
          <span className="flex items-center gap-1.5" title={t('audio.wind')}><Wind size={15} aria-hidden />{pct(a.wind_energy)}</span>
        </span>
      </div>
    </div>
  );
}
