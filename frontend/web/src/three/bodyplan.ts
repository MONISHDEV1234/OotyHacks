// Which code-built body to show for a species or a taxonomic placement. No three.js here (kept out of the main bundle).
import type { Bucket, Species, TaxonomyPlacement } from '@/lib/types';

export type Plan =
  | 'frog' | 'toad' | 'bullfrog' | 'cricket' | 'katydid' | 'cicada'
  | 'deer' | 'muntjac' | 'gaur' | 'tahr' | 'boar' | 'elephant' | 'tiger' | 'leopard' | 'cat' | 'civet' | 'canid' | 'macaque' | 'langur' | 'squirrel' | 'giant_squirrel'
  | 'lizard' | 'monitor' | 'skink' | 'snake' | 'cobra';

const GENUS: Record<string, Plan> = {
  Rusa: 'deer', Axis: 'deer', Muntiacus: 'muntjac', Moschiola: 'muntjac', Bos: 'gaur', Nilgiritragus: 'tahr', Sus: 'boar',
  Elephas: 'elephant', Panthera: 'leopard', Prionailurus: 'leopard', Felis: 'cat', Paradoxurus: 'civet', Viverricula: 'civet',
  Cuon: 'canid', Canis: 'canid', Vulpes: 'canid', Semnopithecus: 'langur', Macaca: 'macaque', Trachypithecus: 'langur',
  Ratufa: 'giant_squirrel', Funambulus: 'squirrel', Petaurista: 'giant_squirrel',
  Duttaphrynus: 'toad', Hoplobatrachus: 'bullfrog', Polypedates: 'frog', Euphlyctis: 'frog', Raorchestes: 'frog', Uperodon: 'toad',
  Nyctibatrachus: 'frog', Fejervarya: 'frog', Minervarya: 'frog', Indosylvirana: 'frog', Micrixalus: 'frog', Ghatixalus: 'frog',
  Gryllus: 'cricket', Teleogryllus: 'cricket', Mecopoda: 'katydid', Platypleura: 'cicada',
  Varanus: 'monitor', Calotes: 'lizard', Psammophilus: 'lizard', Eutropis: 'skink', Ptyas: 'snake', Naja: 'cobra', Daboia: 'snake',
};
const FAMILY: Record<string, Plan> = {
  Ranidae: 'frog', Rhacophoridae: 'frog', Dicroglossidae: 'frog', Nyctibatrachidae: 'frog', Micrixalidae: 'frog', Ranixalidae: 'frog',
  Microhylidae: 'toad', Bufonidae: 'toad', Gryllidae: 'cricket', Tettigoniidae: 'katydid', Cicadidae: 'cicada',
  Cervidae: 'deer', Tragulidae: 'muntjac', Bovidae: 'gaur', Suidae: 'boar', Elephantidae: 'elephant', Felidae: 'cat',
  Viverridae: 'civet', Herpestidae: 'civet', Canidae: 'canid', Cercopithecidae: 'macaque', Sciuridae: 'squirrel',
  Agamidae: 'lizard', Varanidae: 'monitor', Scincidae: 'skink', Colubridae: 'snake', Viperidae: 'snake', Elapidae: 'cobra',
};
const WORDS: [RegExp, Plan][] = [
  [/bullfrog/i, 'bullfrog'], [/toad/i, 'toad'], [/frog/i, 'frog'], [/cricket/i, 'cricket'], [/katydid|bush-?cricket/i, 'katydid'],
  [/cicada/i, 'cicada'], [/elephant/i, 'elephant'], [/squirrel/i, 'squirrel'], [/langur/i, 'langur'], [/macaque|monkey/i, 'macaque'],
  [/muntjac|mouse-deer/i, 'muntjac'], [/deer|sambar|chital/i, 'deer'], [/tahr|goat/i, 'tahr'], [/gaur|bison/i, 'gaur'],
  [/boar|pig/i, 'boar'], [/tiger/i, 'tiger'], [/leopard/i, 'leopard'], [/cat\b/i, 'cat'], [/civet|mongoose/i, 'civet'], [/dhole|jackal|fox|dog/i, 'canid'],
  [/cobra/i, 'cobra'], [/snake|viper|krait/i, 'snake'], [/monitor/i, 'monitor'], [/skink/i, 'skink'], [/lizard|agama/i, 'lizard'],
];

export function planOf(species?: Species, tax?: TaxonomyPlacement): Plan | null {
  if (species?.scientific.startsWith('Panthera tigris')) return 'tiger'; // the genus alone would give the leopard
  const genus = species?.scientific.split(' ')[0];
  const hit = (genus && GENUS[genus]) || (tax?.genus && GENUS[tax.genus]) || (tax?.family && FAMILY[tax.family]);
  if (hit) return hit;
  const name = species?.common ?? '';
  return WORDS.find(([re]) => re.test(name))?.[1] ?? null;
}

/** What the stage shows. `ghost` = a grey group silhouette for unfamiliar or ambiguous sounds, never an identification. */
export interface Subject { plan: Plan | null; ghost: boolean; color: string }

/** Known species get their own body; unfamiliar and ambiguous get the closest group's shape as a dimmer, tinted ghost hologram; noise gets none. */
export function subjectFor(bucket: Bucket, color: string, species?: Species, tax?: TaxonomyPlacement): Subject {
  if (bucket === 'noise') return { plan: null, ghost: false, color };
  if (bucket === 'known') return { plan: planOf(species, tax), ghost: false, color };
  return { plan: planOf(undefined, tax) ?? planOf(species), ghost: true, color };
}
