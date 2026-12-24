// Real photos for the example cards when the site runs on sample data, whose own pictures are only drawn.
// They illustrate the answer and were not analysed, so every card says "Example photo". From Wikimedia Commons, scaled down.
import type { Observation } from '@/lib/types';
import bushFrog from './bush-frog.webp';
import glidingFrog from './gliding-frog.webp';
import shola from './shola.webp';
import toad from './toad.webp';
import wildBoar from './wild-boar.webp';

export interface Photo { src: string; alt: string; by: string; licence: string; page: string; focus?: string }
/** `focus`: the point that stays in view when the card crops the photo. */
const commons = (src: string, alt: string, by: string, licence: string, file: string, focus?: string): Photo => ({ src, alt, by, licence, focus, page: `https://commons.wikimedia.org/wiki/File:${file}` });

const SPECIES: Record<string, Photo> = {
  'Duttaphrynus melanostictus': commons(toad, 'Common Asian toad', 'Jeevan Jose', 'CC BY-SA 4.0', 'Duttaphrynus_melanostictus-Kadavoor-2016-08-08-001.jpg'),
  'Raorchestes tinniens': commons(bushFrog, 'Tinkling bush frog', 'Anagha devi', 'CC BY-SA 4.0', 'Raorchestes_tinniens.jpg', '58% 50%'),
  'Sus scrofa': commons(wildBoar, 'Wild boar', 'PJeganathan', 'CC BY-SA 3.0', 'Face_of_the_Wild_boar_from_North_India.jpg', '62% 50%'),
};
/** An animal on none of the models' species lists. */
const STRANGER = commons(glidingFrog, 'Malabar gliding frog', 'Drashokk', 'CC BY-SA 4.0', 'Malabar_gliding_frog_at_Thattekad.jpg');
const EMPTY = commons(shola, 'Shola forest', 'Davidvraju', 'CC0', 'Shola_Forest_Silent_valley_NP_(2).jpg');

/** One photo, two for "it could be A or B", or none when a species has no photo here. */
export function examplePhotos({ fusion: f }: Observation): Photo[] {
  if (f.bucket === 'unfamiliar') return [STRANGER];
  if (f.bucket === 'noise') return [EMPTY];
  const found = f.top.slice(0, f.bucket === 'known' ? 1 : 2).map((s) => SPECIES[s.species.scientific]);
  return found.length && found.every((p) => !!p) ? found : [];
}
