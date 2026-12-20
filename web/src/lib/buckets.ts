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
  ink1: '#e9efea', ink2: '#92a39c', hairline: '#1c272a', axis: '#2e3d3f', brand900: '#c8e46a', brand700: '#c8e46a',
  surface: '#0b1115', mist: '#142024', plane: '#04070a',
};
// sequential on a dark surface: one yellow-green hue, dark (low) to light (high)
export const SEQ = ['#142019', '#1d3021', '#2b4628', '#3f602e', '#5a7d34', '#86a63f', '#c8e46a'];
