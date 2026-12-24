// Spectrogram geometry (HTK mel), the same as backend/ooty_data/gold/media.py.
import type { SpecMeta } from './types';

export const mel = (f: number) => 2595 * Math.log10(1 + f / 700);
export const melInv = (m: number) => 700 * (10 ** (m / 2595) - 1);
export const freqToY = (f: number, s: Pick<SpecMeta, 'height_px' | 'f_min' | 'f_max'>) =>
  s.height_px * (1 - (mel(f) - mel(s.f_min)) / (mel(s.f_max) - mel(s.f_min)));
export const DEFAULT_SPEC: SpecMeta = { px_per_s: 100, height_px: 256, f_min: 50, f_max: 16000, scale: 'mel_htk', colormap: 'magma' };
