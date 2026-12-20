import { describe, expect, it } from 'vitest';
import { build, HERO_CLUSTER, HERO_OBS, THRESHOLDS } from './fixtures';

describe('mock fixtures', () => {
  const db = build();
  it('builds every observation with a valid site', () => {
    expect(db.observations).toHaveLength(600);
    const sites = new Set(db.overview.sites.map((s) => s.id));
    expect(db.observations.every((o) => sites.has(o.site_id))).toBe(true);
  });
  it('keeps the story hero consistent: unfamiliar, in the hero cluster, below the similarity threshold', () => {
    const hero = db.byId.get(HERO_OBS)!;
    expect(hero.fusion.bucket).toBe('unfamiliar');
    expect(hero.cluster_id).toBe(HERO_CLUSTER);
    expect(hero.fusion.closest_known!.similarity).toBeLessThan(1 - THRESHOLDS.tau_novel);
    expect(db.inbox[0]!.ref_id).toBe(HERO_CLUSTER);
  });
  it('ranks the inbox by score, hero first', () => {
    const scores = db.inbox.map((x) => x.priority.score);
    expect(scores).toEqual([...scores].sort((a, b) => b - a));
  });
  it('has no empty cluster', () => {
    expect(db.clusters.filter((c) => !c.size || !c.exemplars.length).map((c) => c.id)).toEqual([]);
  });
  it('never gives a species headline outside the known bucket', () => {
    expect(db.summaries.filter((s) => s.bucket !== 'known' && s.headline_species)).toEqual([]);
  });
});
