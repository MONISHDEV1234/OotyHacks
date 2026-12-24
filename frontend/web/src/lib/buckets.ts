// The only source of bucket colours for chart and canvas code (CSS uses the matching tokens).
import { CircleCheck, CircleHelp, Compass, Wind, type LucideIcon } from 'lucide-react';
import type { Bucket } from './types';

export const BUCKETS: Bucket[] = ['known', 'unfamiliar', 'ambiguous', 'noise'];
export const BUCKET: Record<Bucket, { light: string; dark: string; icon: LucideIcon; labelKey: string }> = {
  known: { light: '#2bb39a', dark: '#2bb39a', icon: CircleCheck, labelKey: 'bucket.known' },
  unfamiliar: { light: '#e4572e', dark: '#e4572e', icon: Compass, labelKey: 'bucket.unfamiliar' },
  ambiguous: { light: '#8c7be0', dark: '#8c7be0', icon: CircleHelp, labelKey: 'bucket.ambiguous' },
  noise: { light: '#6b7280', dark: '#6b7280', icon: Wind, labelKey: 'bucket.noise' },
};
export const INK = {
  ink1: '#e8efeb', ink2: '#8fa097', hairline: '#152019', axis: '#2a3a31', brand900: '#3ee08f', brand700: '#3ee08f', brand300: '#8af2bf',
  surface: '#060a08', mist: '#0d1611', plane: '#010302', holo: '#d9e0dc',
};
// sequential on a dark surface: one green hue, dark (low) to light (high)
export const SEQ = ['#0c1a12', '#11291b', '#173c27', '#1f5535', '#2a7347', '#349a5f', '#3ee08f'];
