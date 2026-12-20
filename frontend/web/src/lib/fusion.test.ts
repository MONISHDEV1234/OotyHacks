import { describe, expect, it } from 'vitest';
import { combine, decide, opinion, reliability } from './fusion';
import type { ModalityOpinion, Thresholds } from './types';

const th: Thresholds = { tau_noise: 0.7, tau_novel: 0.38, tau_conflict: 0.4, tau_uncertainty: 0.5, tau_margin: 0.15 };
const mod = (evidence: Record<string, number>, o: Partial<ModalityOpinion> = {}): ModalityOpinion => ({
  present: true, quality: 0.9, energy_norm: 0.1, weight: 0, evidence, novelty: 0.1, p_noise: 0.05, top: [], ...o,
});
const run = (m: ModalityOpinion[]) => decide(m, 0.6, th);

describe('fusion (doc 05)', () => {
  it('gives a missing modality weight 0 and a vacuous opinion', () => {
    expect(reliability({ present: false, quality: 1, energy_norm: 0 }, 0.6)).toBe(0);
    const o = opinion([0, 0, 0], 0);
    expect(o.u).toBeCloseTo(1, 12);
    const x = opinion([9, 1, 0], 1);
    const { out, conflict } = combine(x, o);
    expect(conflict).toBeCloseTo(0, 12);
    expect(out.u).toBeCloseTo(x.u, 12);
    expect(out.b[0]).toBeCloseTo(x.b[0]!, 12);
  });
  it('row 1: nothing usable is ambiguous / low_quality', () => {
    expect(run([]).reason).toBe('low_quality');
    expect(run([mod({ a: 50 }, { quality: 0.1 })]).reason).toBe('low_quality');
    expect(run([mod({ a: 50 }, { present: false })]).reason).toBe('low_quality');
  });
  it('row 2: noise only when every present modality says noise', () => {
    expect(run([mod({ a: 1 }, { p_noise: 0.9 })]).bucket).toBe('noise');
    expect(run([mod({ a: 60, b: 0 }, { p_noise: 0.9 }), mod({ a: 60, b: 0 })]).bucket).not.toBe('noise');
  });
  it('row 3: high novelty is unfamiliar, even with confident evidence', () => {
    expect(run([mod({ a: 60, b: 0 }, { novelty: 0.8 })]).reason).toBe('novel');
  });
  it('row 4: confident disagreement is conflict, with a co-occurrence hint', () => {
    const r = run([mod({ a: 40, b: 0 }), mod({ a: 0, b: 40 })]);
    expect(r.reason).toBe('conflict');
    expect(r.conflict).toBeGreaterThanOrEqual(th.tau_conflict);
    expect(r.co_occurrence_hint).toBe(true);
  });
  it('row 5: weak evidence is high_uncertainty', () => {
    expect(run([mod({ a: 1, b: 0, c: 0 })]).reason).toBe('high_uncertainty');
  });
  it('row 6: two close candidates is low_margin', () => {
    expect(run([mod({ a: 20, b: 19, c: 0 })]).reason).toBe('low_margin');
  });
  it('row 7: otherwise known', () => {
    const r = run([mod({ a: 60, b: 1, c: 0 }), mod({ a: 50, b: 0, c: 0 })]);
    expect(r.bucket).toBe('known');
    expect(r.top[0]?.key).toBe('a');
  });
});
