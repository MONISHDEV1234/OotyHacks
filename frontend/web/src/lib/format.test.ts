import { expect, it } from 'vitest';
import { clipUrl } from './format';

it('clipUrl finds the sound of a small spectrogram, for pipeline and mock files', () => {
  expect(clipUrl('/media/spec_mini/aud_1.webp')).toBe('/media/clip/aud_1.ogg');
  expect(clipUrl('/snapshot/media/spec_mini/aud_1.webp')).toBe('/snapshot/media/clip/aud_1.ogg');
  expect(clipUrl('/media/spec/obs_1.webp')).toBe('/media/audio/obs_1.wav');
});
