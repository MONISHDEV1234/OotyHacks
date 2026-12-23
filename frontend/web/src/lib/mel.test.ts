import { describe, expect, it } from 'vitest';
import { DEFAULT_SPEC, freqToY, mel, melInv } from './mel';

describe('spectrogram geometry', () => {
  it('puts f_min at the bottom and f_max at the top', () => {
    expect(freqToY(50, DEFAULT_SPEC)).toBeCloseTo(256, 6);
    expect(freqToY(16000, DEFAULT_SPEC)).toBeCloseTo(0, 6);
  });
  it('round-trips a known frequency', () => {
    expect(melInv(mel(4000))).toBeCloseTo(4000, 6);
    expect(mel(1000)).toBeCloseTo(999.99, 1);
  });
});
