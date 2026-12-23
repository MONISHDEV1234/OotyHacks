import type { Band } from './types';

export const pct = (p: number) => `${Math.round(p * 100)}%`;
export const sim = (v: number) => v.toFixed(2);
export const metres = (m: number) => `${Math.round(m).toLocaleString('en-IN')} m`;
/** site_the_nilgiris → The Nilgiris */
export const siteName = (id: string) => id.replace(/^site_/, '').split('_').map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
export const count = (n: number) => n.toLocaleString('en-IN');
const IST = { timeZone: 'Asia/Kolkata' } as const;
export const time = (iso: string) => new Intl.DateTimeFormat('en-GB', { ...IST, hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(iso));
export const date = (iso: string) => new Intl.DateTimeFormat('en-GB', { ...IST, day: 'numeric', month: 'short', year: 'numeric' }).format(new Date(iso));
export const duration = (s: number) => (s < 60 ? `${Math.round(s)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`);
/** Band cut-offs: High ≥ 0.80, Medium ≥ 0.50 (chosen here; not fixed by the contract). */
export const bandOf = (p: number): Band => (p >= 0.8 ? 'high' : p >= 0.5 ? 'medium' : 'low');
/** The sound behind a small spectrogram. The pipeline writes spec_mini/x.webp and clip/x.ogg; mocks use spec/ and audio/. */
export const clipUrl = (spec: string) => (spec.includes('/spec_mini/')
  ? spec.replace('/spec_mini/', '/clip/').replace('.webp', '.ogg')
  : spec.replace('/spec/', '/audio/').replace('.webp', '.wav'));
