// frontendDocs/05 §7: rules 2–3 re-run over the test-set scores. Used by the slider and by the mock metrics,
// so the values at the default threshold are identical by construction.
import { BUCKETS } from './buckets';
import type { Bucket, Metrics } from './types';

export function openSet(items: Metrics['item_scores'], tauNovel: number, tauNoise: number) {
  const counts = Object.fromEntries(BUCKETS.map((b) => [b, 0])) as Record<Bucket, number>;
  let tp = 0, fp = 0, unknown = 0, falseKnown = 0;
  for (const it of items) {
    const b: Bucket = it.p_noise >= tauNoise ? 'noise' : it.novelty >= tauNovel ? 'unfamiliar' : it.sure === false ? 'ambiguous' : 'known';
    counts[b]++;
    if (it.is_unknown) {
      unknown++;
      if (b === 'unfamiliar') tp++;
      if (b === 'known') falseKnown++;
    } else if (b === 'unfamiliar') fp++;
  }
  const recall = unknown ? tp / unknown : 0;
  const precision = tp + fp ? tp / (tp + fp) : 0;
  return {
    counts, recall, falseKnown: unknown ? falseKnown / unknown : 0,
    f1: precision + recall ? (2 * precision * recall) / (precision + recall) : 0,
  };
}
