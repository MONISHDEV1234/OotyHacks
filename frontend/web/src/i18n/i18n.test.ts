import { describe, expect, it } from 'vitest';
import en from './en.json';
import ta from './ta.json';
import script from '../features/story/script.json';

const keys = (o: object, prefix = ''): string[] => Object.entries(o).flatMap(([k, v]) => (typeof v === 'string' ? [prefix + k] : keys(v as object, `${prefix}${k}.`)));
const get = (o: object, key: string) => key.split('.').reduce<unknown>((a, k) => (a as Record<string, unknown> | undefined)?.[k], o) as string | undefined;
const sources = import.meta.glob('../**/*.tsx', { query: '?raw', import: 'default', eager: true }) as Record<string, string>;

describe('i18n', () => {
  it('every literal key used in components exists in English', () => {
    const used = Object.values(sources).flatMap((s) => [...s.matchAll(/\bt\('([\w.]+)'/g)].map((m) => m[1]!));
    expect(used.length).toBeGreaterThan(100);
    expect([...new Set(used)].filter((k) => get(en, k) === undefined)).toEqual([]);
  });
  it('Tamil has no keys that English lacks, and keeps the same placeholders', () => {
    const slots = (s: string) => (s.match(/{{\w+}}/g) ?? []).sort();
    for (const k of keys(ta)) expect(slots(get(ta, k)!), k).toEqual(slots(get(en, k)!));
  });
  it('story captions are at most 25 words', () => {
    for (const s of script.steps) expect(get(en, s.caption_key)!.split(/\s+/).length, s.caption_key).toBeLessThanOrEqual(25);
  });
});
