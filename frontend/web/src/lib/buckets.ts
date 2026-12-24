// The only source of bucket colours for chart and canvas code (CSS uses the matching tokens).
import { CircleCheck, CircleHelp, Compass, Wind, type LucideIcon } from 'lucide-react';
import type { Bucket } from './types';

export const BUCKETS: Bucket[] = ['known', 'unfamiliar', 'ambiguous', 'noise'];
export const BUCKET: Record<Bucket, { light: string; dark: string; icon: LucideIcon; labelKey: string }> = {
  known: { light: '#27bea5', dark: '#27bea5', icon: CircleCheck, labelKey: 'bucket.known' },
  unfamiliar: { light: '#f7693b', dark: '#f7693b', icon: Compass, labelKey: 'bucket.unfamiliar' },
  ambiguous: { light: '#a18cf0', dark: '#a18cf0', icon: CircleHelp, labelKey: 'bucket.ambiguous' },
  noise: { light: '#74817c', dark: '#74817c', icon: Wind, labelKey: 'bucket.noise' },
};
export const INK = {
  ink1: '#f0f5f1', ink2: '#a9b8ae', ink3: '#819288', hairline: '#22302a', axis: '#40534a', brand900: '#c2f0ae', brand700: '#a6e492', brand300: '#dcfacf',
  surface: '#101a15', surface3: '#21302a', mist: '#1a2721', plane: '#080e0b', holo: '#dfe6e1',
};
// sequential on a dark surface: one leaf green, dark (low) to light (high)
export const SEQ = ['#1c2b22', '#29402f', '#37573d', '#48714c', '#5f8f5e', '#80b975', '#a6e492'];
