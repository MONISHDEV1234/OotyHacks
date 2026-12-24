import type { LucideIcon } from 'lucide-react';
import { AudioLines, Ghost, HeartPulse, Inbox, LayoutGrid, MapPin, Mountain, Orbit, Rows3, ScanLine, ShieldCheck } from 'lucide-react';

/** `also`: the address of single items that belong to this page, such as one recording. */
export interface PageLink { to: string; label: string; blurb: string; icon: LucideIcon; also?: string }
export interface PageGroup { label: string; pages: PageLink[] }

/** Every page, grouped by what it is for. One list for the header and the landing page, so they never disagree. */
export const GROUPS: PageGroup[] = [
  {
    label: 'home.groups.see',
    pages: [
      { to: '/observations', label: 'nav.observations', blurb: 'home.blurb.observations', icon: LayoutGrid },
      { to: '/sites', label: 'nav.sites', blurb: 'home.blurb.sites', icon: MapPin },
      { to: '/feed', label: 'nav.feed', blurb: 'home.blurb.feed', icon: Rows3, also: '/obs/' },
      { to: '/soundscapes', label: 'nav.soundscapes', blurb: 'home.blurb.soundscapes', icon: AudioLines, also: '/soundscape/' },
    ],
  },
  {
    label: 'home.groups.find',
    pages: [
      { to: '/discover', label: 'nav.discover', blurb: 'home.blurb.discover', icon: Orbit },
      { to: '/inbox', label: 'nav.inbox', blurb: 'home.blurb.inbox', icon: Inbox },
      { to: '/analyze', label: 'nav.analyze', blurb: 'home.blurb.analyze', icon: ScanLine },
    ],
  },
  {
    label: 'home.groups.read',
    pages: [
      { to: '/ecology', label: 'nav.ecology', blurb: 'home.blurb.ecology', icon: Mountain },
      { to: '/ghost', label: 'nav.ghost', blurb: 'home.blurb.ghost', icon: Ghost },
    ],
  },
  {
    label: 'home.groups.check',
    pages: [
      { to: '/data', label: 'nav.data', blurb: 'home.blurb.data', icon: HeartPulse },
      { to: '/trust', label: 'nav.trust', blurb: 'home.blurb.trust', icon: ShieldCheck },
    ],
  },
];

export const isAt = (p: PageLink, pathname: string) => pathname === p.to || pathname.startsWith(`${p.to}/`) || (!!p.also && pathname.startsWith(p.also));
export const groupAt = (pathname: string) => GROUPS.find((g) => g.pages.some((p) => isAt(p, pathname)));
