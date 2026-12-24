import { Pause, Play, X } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Brackets } from '@/components/evidence/Scan';
import { usePlayer } from '@/lib/player';
import type { ImageEvidence } from '@/lib/types';

const BARS = 110;
/** Loudest sample in each of BARS equal parts, 0-1. */
async function peaks(file: File): Promise<number[]> {
  const ctx = new OfflineAudioContext(1, 1, 22050);
  const data = (await ctx.decodeAudioData(await file.arrayBuffer())).getChannelData(0), step = Math.max(1, Math.floor(data.length / BARS));
  const out = Array.from({ length: BARS }, (_, i) => { let m = 0; for (let k = i * step; k < Math.min(data.length, (i + 1) * step); k += 4) m = Math.max(m, Math.abs(data[k]!)); return m; });
  const top = Math.max(...out, 1e-6);
  return out.map((v) => v / top);
}

/** The chosen file itself: a photo or the shape of the sound. A scan line crosses it while it is analysed; then the found animal is framed. */
export function FilePreview({ file, audio, reading, found, onRemove }: { file: File; audio: boolean; reading: boolean; found?: ImageEvidence; onRemove?: () => void }) {
  const { t } = useTranslation();
  const [url, setUrl] = useState('');
  const [ratio, setRatio] = useState(4 / 3);
  const [wave, setWave] = useState<number[]>();
  useEffect(() => { const u = URL.createObjectURL(file); setUrl(u); return () => URL.revokeObjectURL(u); }, [file]);
  useEffect(() => { if (audio) void peaks(file).then(setWave).catch(() => setWave([])); }, [file, audio]);
  const mine = usePlayer((s) => s.url === url), playing = usePlayer((s) => mine && s.playing), toggle = usePlayer((s) => s.toggle);
  const k = usePlayer((s) => (mine && s.duration ? s.time / s.duration : 0));
  const bars = useMemo(() => wave?.map((v, i) => <rect key={i} x={i * 4} y={50 - Math.max(1.5, v * 46)} width={2.4} height={Math.max(3, v * 92)} rx={1.2} className="stamp" style={{ animationDelay: `${i * 4}ms`, transformBox: 'fill-box', transformOrigin: 'center' }} />), [wave]);

  return (
    <li className="rise flex flex-col overflow-hidden rounded-control border border-hairline bg-media">
      <div className="relative mx-auto w-full flex-1 overflow-hidden" style={audio ? { height: 150 } : { aspectRatio: ratio, maxWidth: `calc(20rem * ${ratio})` }}>
        {audio ? (
          <svg viewBox={`0 0 ${BARS * 4} 100`} preserveAspectRatio="none" className="absolute inset-x-4 inset-y-3 h-[calc(100%-1.5rem)] w-[calc(100%-2rem)]" role="img" aria-label={t('analyze.wave')}>
            <g fill="var(--color-axis)">{bars}</g>
            <g fill="var(--color-brand-700)" style={{ clipPath: `inset(0 ${100 - k * 100}% 0 0)` }}>{bars}</g>
          </svg>
        ) : url && (
          <>
            <img src={url} alt={t('image.alt')} className={`absolute inset-0 size-full object-cover transition-[filter] duration-500 ${reading ? 'brightness-75' : ''}`} onLoad={(e) => setRatio(e.currentTarget.naturalWidth / e.currentTarget.naturalHeight || 4 / 3)} />
            {found && <svg viewBox={`0 0 ${found.width} ${found.height}`} preserveAspectRatio="xMidYMid slice" className="absolute inset-0 size-full" aria-hidden>{found.boxes.map((b, i) => <Brackets key={i} box={b} />)}</svg>}
          </>
        )}
        {reading && <span className={`scan scan-loop ${audio ? 'scan-x' : 'scan-y'}`} aria-hidden />}
      </div>
      <div className="flex items-center gap-2 border-t border-hairline bg-surface-1 px-2.5 py-1.5">
        {audio && <button type="button" className="btn !p-1.5" onClick={() => void toggle(url, file.name)} aria-label={playing ? t('player.pause') : t('player.play')}>{playing ? <Pause size={13} /> : <Play size={13} />}</button>}
        <span className="flex-1 truncate font-mono text-xs">{file.name}</span>
        {onRemove && <button type="button" className="press rounded-md p-1.5 text-ink-2 hover:bg-mist hover:text-ink-1" onClick={onRemove} aria-label={t('analyze.remove', { name: file.name })}><X size={14} /></button>}
      </div>
    </li>
  );
}
