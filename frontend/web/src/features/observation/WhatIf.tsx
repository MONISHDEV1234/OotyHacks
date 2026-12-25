// Doc 05 recomputed in the browser: switch a modality off or degrade it and watch the decision change.
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';
import { BucketBadge } from '@/components/evidence/badges';
import { Card } from '@/components/ui/layout';
import { Slider } from '@/components/ui/Slider';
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
  // a file without an animal (weight 0 from the server) has no vote while the other file is on
  const voting = names.some((n) => state[n].on && o[n]!.weight > 0);
  const mods = names.map((n) => ({ ...o[n]!, present: state[n].on && !(voting && o[n]!.weight === 0), quality: state[n].q }));
  const r = decide(mods, m.lambda, m.thresholds);
  const weights = Object.fromEntries(names.map((n, i) => [n, reliability(mods[i]!, m.lambda)]));
  const changed = r.bucket !== o.fusion.bucket;

  return (
    <Card title={t('whatif.title')} sub={t('whatif.sub')} story="whatif-panel">
      <FusionFlow weights={weights} bucket={r.bucket} />
      <div className="mt-4 space-y-3">
        {names.map((n) => (
          <div key={n} className="flex items-center gap-3">
            <label className="flex w-24 cursor-pointer items-center gap-2.5"><input type="checkbox" className="size-4" checked={state[n].on} onChange={(e) => setState((s) => ({ ...s, [n]: { ...s[n], on: e.target.checked } }))} />{t(`modality.${n}`)}</label>
            <Slider className="min-w-0 flex-1" value={state[n].q} disabled={!state[n].on} label={t('whatif.quality', { m: t(`modality.${n}`) })} onChange={(q) => setState((s) => ({ ...s, [n]: { ...s[n], q } }))} />
            <span className="w-9 text-right text-sm text-ink-2">{state[n].q.toFixed(2)}</span>
          </div>
        ))}
      </div>
      <div className="mt-5 flex items-center justify-between gap-2 rounded-control bg-plane/55 p-3" aria-live="polite">
        <span key={r.bucket} className="stamp inline-block"><BucketBadge bucket={r.bucket} /></span>
        <button className="btn btn-quiet btn-sm" onClick={() => setState({ audio: { on: true, q: o.audio?.quality ?? 0 }, image: { on: true, q: o.image?.quality ?? 0 } })}>{t('whatif.reset')}</button>
      </div>
      <p className="mt-3 text-ink-2">{t(`reason.${r.reason}`)}{changed && <b className="font-medium text-ink-1"> {t('whatif.changed')}</b>}</p>
      <p className="mt-3 text-[13px] text-ink-3">{t('whatif.note')}</p>
    </Card>
  );
}
