// Doc 05 recomputed in the browser: switch a modality off or degrade it and watch the decision change.
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';
import { BucketBadge } from '@/components/evidence/badges';
import { Card } from '@/components/ui/layout';
import { decide, reliability } from '@/lib/fusion';
import type { Metrics, Observation } from '@/lib/types';
import { FusionFlow } from './FusionFlow';

export function WhatIf({ o, m }: { o: Observation; m: Metrics }) {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const preset = params.get('whatif');
  const initial = () => ({
    audio: { on: preset !== 'audio_off', q: o.audio?.quality ?? 0 },
    image: { on: preset !== 'image_off', q: o.image?.quality ?? 0 },
  });
  const [state, setState] = useState(initial);
  const names = (['audio', 'image'] as const).filter((n) => o[n]);
  const mods = names.map((n) => ({ ...o[n]!, present: state[n].on, quality: state[n].q }));
  const r = decide(mods, m.lambda, m.thresholds);
  const weights = Object.fromEntries(names.map((n, i) => [n, reliability(mods[i]!, m.lambda)]));
  const changed = r.bucket !== o.fusion.bucket;

  return (
    <Card tag={t('whatif.tag')} title={t('whatif.title')} story="whatif-panel">
      <FusionFlow weights={weights} bucket={r.bucket} />
      {names.map((n) => (
        <div key={n} className="mt-2 flex items-center gap-2">
          <label className="flex w-24 items-center gap-1.5"><input type="checkbox" checked={state[n].on} onChange={(e) => setState((s) => ({ ...s, [n]: { ...s[n], on: e.target.checked } }))} />{t(`modality.${n}`)}</label>
          <input type="range" min={0} max={1} step={0.01} value={state[n].q} disabled={!state[n].on} className="flex-1 accent-brand-700"
            aria-label={t('whatif.quality', { m: t(`modality.${n}`) })} onChange={(e) => setState((s) => ({ ...s, [n]: { ...s[n], q: Number(e.target.value) } }))} />
          <span className="w-9 text-right font-mono text-xs">{state[n].q.toFixed(2)}</span>
        </div>
      ))}
      <div className="mt-3 flex items-center justify-between gap-2" aria-live="polite">
        <span key={r.bucket} className="stamp inline-block"><BucketBadge bucket={r.bucket} /></span>
        <button className="btn" onClick={() => setState({ audio: { on: true, q: o.audio?.quality ?? 0 }, image: { on: true, q: o.image?.quality ?? 0 } })}>{t('whatif.reset')}</button>
      </div>
      <p className="mt-2">{t(`reason.${r.reason}`)}{changed && <b> · {t('whatif.changed')}</b>}</p>
      <dl className="mt-2 grid grid-cols-3 gap-2 font-mono text-xs">
        {[['C', r.conflict], ['u', r.uncertainty], ['nov', r.novelty]].map(([k, v]) => <div key={k as string} className="rounded-control bg-plane px-2 py-1"><dt className="text-ink-2">{k}</dt><dd>{(v as number).toFixed(2)}</dd></div>)}
      </dl>
      <p className="tag mt-2">{t('whatif.note')}</p>
    </Card>
  );
}
