// Mock species table (Dataset Plan v5 names). Call shapes and elevation ranges are invented for mock media.
import type { Iucn, Species } from '@/lib/types';

export type Group = 'mammal' | 'reptile' | 'amphibian' | 'insect';
export interface MockSpecies extends Species {
  group: Group; elev: [number, number];
  call?: { f: number; sweep: number; pulse: number; len: number };
}
const s = (key: string, common: string, scientific: string, group: Group, elev: [number, number],
  iucn?: Iucn, call?: [number, number, number, number]): MockSpecies => ({
  key, common, scientific, group, elev, iucn,
  call: call && { f: call[0], sweep: call[1], pulse: call[2], len: call[3] },
});

export const SPECIES: MockSpecies[] = [
  s('sambar', 'Sambar', 'Rusa unicolor', 'mammal', [300, 2400], 'VU', [900, -500, 0, 0.7]),
  s('wild_boar', 'Wild boar', 'Sus scrofa', 'mammal', [300, 2300], 'LC', [420, -120, 14, 0.9]),
  s('indian_muntjac', 'Indian muntjac', 'Muntiacus muntjak', 'mammal', [300, 2200], 'LC', [1500, -900, 0, 0.3]),
  s('asian_elephant', 'Asian elephant', 'Elephas maximus', 'mammal', [300, 1800], 'EN'),
  s('tiger', 'Tiger', 'Panthera tigris', 'mammal', [300, 2300], 'EN'),
  s('asian_palm_civet', 'Asian palm civet', 'Paradoxurus hermaphroditus', 'mammal', [300, 1900], 'LC'),
  s('nilgiri_tahr', 'Nilgiri tahr', 'Nilgiritragus hylocrius', 'mammal', [1800, 2630], 'EN'),
  s('nilgiri_langur', 'Nilgiri langur', 'Semnopithecus johnii', 'mammal', [900, 2400], 'VU'),
  s('indian_giant_squirrel', 'Indian giant squirrel', 'Ratufa indica', 'mammal', [400, 1900], 'LC'),
  s('gaur', 'Gaur', 'Bos gaurus', 'mammal', [300, 2100], 'VU'),
  s('bonnet_macaque', 'Bonnet macaque', 'Macaca radiata', 'mammal', [300, 2000], 'VU'),
  s('palm_squirrel', 'Three-striped palm squirrel', 'Funambulus palmarum', 'mammal', [300, 2000], 'LC', [4200, 600, 8, 1.4]),
  s('bengal_monitor', 'Bengal monitor', 'Varanus bengalensis', 'reptile', [200, 1500], 'NT'),
  s('garden_lizard', 'Oriental garden lizard', 'Calotes versicolor', 'reptile', [100, 1900], 'LC'),
  s('rat_snake', 'Indian rat snake', 'Ptyas mucosa', 'reptile', [100, 1800]),
  s('spectacled_cobra', 'Spectacled cobra', 'Naja naja', 'reptile', [100, 1800]),
  s('russells_viper', "Russell's viper", 'Daboia russelii', 'reptile', [100, 1700]),
  s('keeled_grass_skink', 'Keeled grass skink', 'Eutropis carinata', 'reptile', [100, 1600]),
  s('asian_common_toad', 'Asian common toad', 'Duttaphrynus melanostictus', 'amphibian', [100, 2200], 'LC', [1300, 120, 24, 1.8]),
  s('indian_bullfrog', 'Indian bullfrog', 'Hoplobatrachus tigerinus', 'amphibian', [100, 1600], 'LC', [700, -150, 9, 0.6]),
  s('common_tree_frog', 'Common tree frog', 'Polypedates maculatus', 'amphibian', [200, 1700], 'LC', [2100, 300, 30, 0.45]),
  s('skipper_frog', 'Indian skipper frog', 'Euphlyctis cyanophlyctis', 'amphibian', [100, 2000], 'LC', [1800, 200, 18, 0.35]),
  s('field_cricket', 'Field cricket', 'Gryllus sp.', 'insect', [300, 2300], undefined, [4800, 0, 32, 2.6]),
  s('katydid', 'Katydid', 'Mecopoda sp.', 'insect', [300, 2100], undefined, [8200, 0, 11, 2.2]),
  s('cicada', 'Cicada', 'Platypleura sp.', 'insect', [300, 2000], undefined, [6200, 900, 70, 3.2]),
];
export const KEYS = SPECIES.map((x) => x.key);
export const byKey = new Map(SPECIES.map((x) => [x.key, x]));
export const species = (key: string): Species => {
  const x = byKey.get(key)!;
  return { key: x.key, common: x.common, scientific: x.scientific, iucn: x.iucn };
};
export const hasAudio = (x: MockSpecies) => x.group !== 'reptile' && !!x.call;
export const hasImage = (x: MockSpecies) => x.group !== 'insect';
