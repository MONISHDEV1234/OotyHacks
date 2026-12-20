// Stylised low-poly animals built from primitives. +x is forward, y is up, feet on y = 0.
// Each rig exposes update(t, level, high) so the body moves with the live sound.
import * as T from 'three';
import type { Plan } from './bodyplan';

export interface Rig { root: T.Group; mouth: T.Object3D; update: (t: number, lv: number, hi: number) => void }

const mat = (color: string, o: T.MeshStandardMaterialParameters = {}) => new T.MeshStandardMaterial({ color, flatShading: true, roughness: 0.82, metalness: 0, ...o });
function mesh(g: T.BufferGeometry, m: T.Material) { const x = new T.Mesh(g, m); x.castShadow = true; x.receiveShadow = true; return x; }
function ell(rx: number, ry: number, rz: number, m: T.Material, seg = 9) {
  const x = mesh(new T.SphereGeometry(1, seg, Math.max(5, Math.round(seg * 0.7))), m);
  x.scale.set(rx, ry, rz);
  return x;
}
/** cylinder hanging down from its pivot */
function limb(r0: number, r1: number, len: number, m: T.Material, seg = 6) { const g = new T.CylinderGeometry(r0, r1, len, seg); g.translate(0, -len / 2, 0); return mesh(g, m); }
/** cylinder rising up from its pivot */
function stalk(rTop: number, rBot: number, len: number, m: T.Material, seg = 6) { const g = new T.CylinderGeometry(rTop, rBot, len, seg); g.translate(0, len / 2, 0); return mesh(g, m); }
function cone(r: number, h: number, m: T.Material, seg = 5) { const g = new T.ConeGeometry(r, h, seg); g.translate(0, h / 2, 0); return mesh(g, m); }
function pivot(parent: T.Object3D, x = 0, y = 0, z = 0) { const g = new T.Group(); g.position.set(x, y, z); parent.add(g); return g; }
function put<O extends T.Object3D>(parent: T.Object3D, o: O, x = 0, y = 0, z = 0): O { o.position.set(x, y, z); parent.add(o); return o; }
const SIDES = [1, -1] as const;
/** a chain of segments rising from `parent`; each joint bends by (bz, bx) */
function chain(parent: T.Object3D, n: number, len: number, r0: number, r1: number, m: T.Material, bz: number, bx = 0) {
  const joints: T.Group[] = [];
  let at: T.Object3D = parent;
  for (let i = 0; i < n; i++) {
    const j = pivot(at, 0, i ? len : 0, 0);
    j.rotation.set(bx, 0, bz);
    const r = r0 + (r1 - r0) * (i / Math.max(1, n - 1));
    j.add(stalk(r * 0.85, r, len * 1.02, m));
    joints.push(j);
    at = j;
  }
  return joints;
}
function tube(points: [number, number, number][], r: number, m: T.Material, seg = 48, radial = 6) {
  return mesh(new T.TubeGeometry(new T.CatmullRomCurve3(points.map((p) => new T.Vector3(...p))), seg, r, radial), m);
}

// ---------------------------------------------------------------- four-legged mammals
interface Q {
  len: number; h: number; girth: number; leg: number; legR: number;
  neck: number; neckR: number; neckAngle: number; head: number; snout: number; ear: number;
  tail: number; tailR: number; tailDroop: number;
  coat: string; dark: string; light?: string; sock?: string;
  antlers?: 'sambar' | 'muntjac'; horns?: 'gaur' | 'tahr'; trunk?: boolean; tusks?: 'elephant' | 'boar';
  hump?: number; stripes?: string; bushy?: boolean; bigEars?: boolean; mask?: string; backStripes?: string; callHead?: number;
}
function quadruped(q: Q): Rig {
  const root = new T.Group();
  const coat = mat(q.coat), dark = mat(q.dark), light = mat(q.light ?? q.coat), sock = mat(q.sock ?? q.coat);
  const baseY = q.leg + q.h * 0.45;
  const body = pivot(root, 0, baseY, 0);
  put(body, ell(q.len / 2, q.h / 2, q.girth / 2, coat));
  const chest = put(body, ell(q.len * 0.27, q.h * 0.53, q.girth * 0.5, coat), q.len * 0.27);
  const chestBase = chest.scale.clone();
  put(body, ell(q.len * 0.25, q.h * 0.5, q.girth * 0.49, coat), -q.len * 0.28);
  put(body, ell(q.len * 0.36, q.h * 0.3, q.girth * 0.42, light), 0, -q.h * 0.2);
  if (q.hump) put(body, ell(q.len * 0.24, q.h * 0.34 * q.hump, q.girth * 0.3, coat), q.len * 0.2, q.h * 0.4);
  const slice = (x: number, k = 1.03) => Math.sqrt(Math.max(0.05, 1 - (2 * x / q.len) ** 2)) * k;
  if (q.stripes) {
    const sm = mat(q.stripes);
    for (let i = 0; i < 8; i++) { const x = -q.len * 0.4 + i * q.len * 0.105; const s = put(body, ell(q.len * 0.016, q.h * 0.5 * slice(x), q.girth * 0.5 * slice(x), sm, 10), x); s.rotation.z = 0.3; }
  }
  if (q.backStripes) { const sm = mat(q.backStripes); for (const z of [-0.18, 0, 0.18]) put(body, ell(q.len * 0.42, q.h * 0.06, q.girth * 0.04, sm), 0, q.h * 0.47, z * q.girth); }

  const legs: T.Group[] = [];
  const reach = q.leg + q.h * 0.3, up = reach * 0.55, lo = reach * 0.45;
  for (const sx of SIDES) for (const sz of SIDES) {
    const p = pivot(body, sx * q.len * 0.33, -q.h * 0.15, sz * q.girth * 0.3);
    p.add(limb(q.legR * 1.6, q.legR, up, coat));
    const knee = pivot(p, 0, -up, 0);
    knee.add(limb(q.legR, q.legR * 0.85, lo, sock));
    put(knee, ell(q.legR * 1.15, q.legR * 0.5, q.legR * 1.05, dark, 6), q.legR * 0.2, -lo);
    legs.push(p);
  }

  const neck = pivot(body, q.len * 0.42, q.h * 0.18, 0);
  neck.rotation.z = -q.neckAngle;
  if (q.neck > 0) neck.add(stalk(q.neckR, q.neckR * 1.3, q.neck * 1.05, coat));
  const head = pivot(neck, 0, q.neck, 0);
  const headZ = q.neckAngle - 0.3;
  head.rotation.z = headZ;
  const H = q.head;
  put(head, ell(H * 0.55, H * 0.47, H * 0.42, coat));
  put(head, ell(q.snout * 0.55, H * 0.3, H * 0.26, coat), H * 0.42 + q.snout * 0.33, -H * 0.12);
  const tip = H * 0.42 + q.snout * 0.85;
  put(head, ell(H * 0.11, H * 0.1, H * 0.14, dark, 6), tip, -H * 0.07);
  const jaw = pivot(head, H * 0.2, -H * 0.27, 0);
  put(jaw, ell(q.snout * 0.5, H * 0.08, H * 0.19, light), H * 0.22 + q.snout * 0.28);
  const eyeM = mat('#0b0b0b', { roughness: 0.3 });
  for (const sz of SIDES) put(head, ell(H * 0.07, H * 0.07, H * 0.05, eyeM, 6), H * 0.3, H * 0.12, sz * H * 0.36);
  if (q.mask) { const mm = mat(q.mask); put(head, ell(H * 0.2, H * 0.12, H * 0.43, mm), H * 0.3, H * 0.1); }
  const ears: T.Group[] = [];
  for (const sz of SIDES) {
    const e = pivot(head, -H * 0.12, H * 0.32, sz * H * 0.3);
    if (q.bigEars) { const flap = put(e, ell(q.ear * 0.06, q.ear * 0.75, q.ear * 0.6, coat), -q.ear * 0.1, -q.ear * 0.45, sz * q.ear * 0.55); flap.rotation.y = sz * 0.2; e.position.set(-H * 0.05, H * 0.1, sz * H * 0.32); }
    else { e.add(cone(q.ear * 0.35, q.ear, coat)); e.rotation.set(sz * 0.85, 0, -0.35); }
    ears.push(e);
  }
  const mouth = put(head, new T.Object3D(), tip + H * 0.05, -H * 0.12);

  if (q.antlers) {
    const am = mat('#c7b48c');
    for (const sz of SIDES) {
      const base = pivot(head, -H * 0.02, H * 0.4, sz * H * 0.17);
      base.rotation.set(sz * 0.35, 0, 0.45);
      const L = q.antlers === 'sambar' ? H * 1.5 : H * 0.6;
      base.add(stalk(H * 0.035, H * 0.06, L, am));
      const brow = pivot(base, 0, L * 0.18, 0); brow.rotation.z = -1.1; brow.add(stalk(H * 0.02, H * 0.035, L * 0.4, am));
      if (q.antlers === 'sambar') { const fork = pivot(base, 0, L, 0); for (const r of [-0.6, 0.5]) { const f = pivot(fork); f.rotation.z = r; f.add(stalk(H * 0.02, H * 0.035, L * 0.35, am)); } }
    }
  }
  if (q.horns) {
    const hm = mat(q.horns === 'gaur' ? '#d8cfb4' : '#3a3a36');
    for (const sz of SIDES) {
      const b = pivot(head, -H * 0.05, H * 0.38, sz * H * 0.22);
      if (q.horns === 'gaur') chain(b, 4, H * 0.16, H * 0.07, H * 0.025, hm, 0.05, sz * 0.55).forEach((j, i) => { if (i) j.rotation.x = -sz * 0.45; });
      else chain(b, 4, H * 0.17, H * 0.06, H * 0.02, hm, 0.42);
    }
  }
  const trunk: T.Group[] = [];
  if (q.trunk) {
    let at: T.Object3D = pivot(head, H * 0.55, -H * 0.1, 0);
    for (let i = 0; i < 8; i++) {
      const j = pivot(at, 0, i ? -H * 0.17 : 0, 0);
      j.add(limb(H * (0.15 - i * 0.012), H * (0.14 - i * 0.012), H * 0.18, coat));
      trunk.push(j); at = j;
    }
    put(at, new T.Object3D(), 0, -H * 0.18).add(mouth);
    mouth.position.set(0, 0, 0);
  }
  if (q.tusks) {
    const tm = mat('#efe8d6', { roughness: 0.4 });
    for (const sz of SIDES) {
      const tk = pivot(head, q.tusks === 'elephant' ? H * 0.45 : tip - H * 0.1, -H * 0.2, sz * H * (q.tusks === 'elephant' ? 0.18 : 0.14));
      tk.add(cone(H * (q.tusks === 'elephant' ? 0.06 : 0.03), H * (q.tusks === 'elephant' ? 0.7 : 0.2), tm));
      tk.rotation.z = q.tusks === 'elephant' ? -2.0 : -0.4;
    }
  }
  const tailBase = pivot(body, -q.len * 0.48, q.h * 0.25, 0);
  let tail: T.Group[];
  if (q.bushy) {
    tail = chain(tailBase, 5, q.tail / 5, q.tailR * 1.4, q.tailR * 2.2, coat, -0.42);
    tail[0]!.rotation.z = 0.5;
  } else {
    const tb = pivot(tailBase); tb.rotation.z = Math.PI + q.tailDroop;
    tail = chain(tb, 3, q.tail / 3, q.tailR * 0.7, q.tailR, coat, -0.12);
  }

  return {
    root, mouth,
    update(t, lv) {
      body.position.y = baseY + Math.sin(t * 1.7) * q.h * 0.008;
      chest.scale.set(chestBase.x * (1 + lv * 0.05), chestBase.y * (1 + Math.sin(t * 1.7) * 0.02 + lv * 0.07), chestBase.z * (1 + lv * 0.06));
      neck.rotation.z = -q.neckAngle + lv * (q.callHead ?? 0.45) + Math.sin(t * 0.5) * 0.04;
      head.rotation.y = Math.sin(t * 0.37) * 0.4 * (1 - lv);
      head.rotation.z = headZ + lv * 0.3;
      jaw.rotation.z = -(0.03 + lv * 0.55);
      ears.forEach((e, i) => { if (q.bigEars) e.rotation.y = (i ? -1 : 1) * (0.15 + Math.sin(t * 1.2) * 0.12 + lv * 0.5); else e.rotation.y = Math.max(0, Math.sin(t * 0.9 + i * 2)) ** 12 * 0.6; });
      tail.forEach((j, i) => { j.rotation.x = Math.sin(t * 1.8 - i * 0.6) * (q.bushy ? 0.08 : 0.18); });
      trunk.forEach((j, i) => { j.rotation.z = 0.05 + Math.sin(t * 0.8 + i * 0.5) * 0.05 + lv * 0.42 * (i / 7 + 0.4); });
      legs.forEach((l, i) => { l.rotation.z = Math.sin(t * 0.6 + i) * 0.02; });
    },
  };
}

// ---------------------------------------------------------------- frogs and toads
interface F { skin: string; belly: string; sac: string; warts?: string; spots?: string; paired?: boolean; eye: string }
function frog(f: F): Rig {
  const root = new T.Group();
  const skin = mat(f.skin), belly = mat(f.belly);
  const body = pivot(root, 0, 0.45, 0);
  body.rotation.z = 0.3;
  const torso = put(body, ell(0.85, 0.42, 0.62, skin));
  const torsoBase = torso.scale.clone();
  put(body, ell(0.48, 0.3, 0.52, skin), 0.62, 0.08);
  put(body, ell(0.3, 0.17, 0.35, skin), 0.95, 0.0);
  put(body, ell(0.75, 0.3, 0.55, belly), 0, -0.14);
  put(body, ell(0.42, 0.02, 0.5, mat('#141414')), 0.8, -0.08);
  const eyeM = mat(f.eye, { roughness: 0.25 }), pupil = mat('#050505', { roughness: 0.2 });
  const eyes: T.Group[] = [];
  for (const sz of SIDES) {
    const e = pivot(body, 0.66, 0.3, sz * 0.3);
    put(e, ell(0.16, 0.16, 0.16, eyeM));
    put(e, ell(0.05, 0.08, 0.05, pupil, 6), 0.08, 0.03, sz * 0.12);
    eyes.push(e);
  }
  if (f.warts) { const wm = mat(f.warts); for (let i = 0; i < 46; i++) { const a = (i * 2.399) % (Math.PI * 2), u = ((i * 0.618) % 1) * 0.9; put(body, ell(0.045, 0.035, 0.045, wm, 5), Math.cos(a) * 0.8 * Math.sqrt(1 - u * u) * 0.95, 0.4 * u, Math.sin(a) * 0.6 * Math.sqrt(1 - u * u) * 0.95); } }
  if (f.spots) { const sm = mat(f.spots); for (let i = 0; i < 9; i++) { const x = -0.55 + (i % 3) * 0.42, z = (Math.floor(i / 3) - 1) * 0.3; put(body, ell(0.12, 0.03, 0.09, sm, 6), x, 0.4 * Math.sqrt(Math.max(0.1, 1 - (x / 0.85) ** 2 - (z / 0.62) ** 2)), z); } }
  for (const sz of SIDES) {
    const fl = pivot(root, 0.6, 0.36, sz * 0.36); fl.rotation.set(-sz * 0.15, 0, 0.2);
    fl.add(limb(0.07, 0.055, 0.38, skin));
    put(root, ell(0.13, 0.03, 0.14, skin, 6), 0.7, 0.03, sz * 0.42);
    put(root, ell(0.42, 0.17, 0.19, skin), -0.38, 0.27, sz * 0.5).rotation.y = sz * 0.55;
    put(root, ell(0.38, 0.1, 0.12, skin), -0.1, 0.13, sz * 0.66).rotation.y = -sz * 0.35;
    put(root, ell(0.4, 0.035, 0.17, skin), 0.12, 0.03, sz * 0.74).rotation.y = sz * 0.25;
  }
  const sacM = mat(f.sac, { transparent: true, opacity: 0.92, roughness: 0.25, flatShading: false });
  const sacs: T.Mesh[] = [];
  const mouth = new T.Object3D();
  if (f.paired) for (const sz of SIDES) sacs.push(put(body, ell(0.24, 0.22, 0.22, sacM, 14), 0.62, -0.08, sz * 0.48));
  else sacs.push(put(body, ell(0.32, 0.27, 0.34, sacM, 14), 0.72, -0.22, 0));
  put(body, mouth, 0.85, -0.1);
  const sacBase = sacs[0]!.scale.clone();
  return {
    root, mouth,
    update(t, lv) {
      const flutter = (1 - lv) * Math.sin(t * 9) * 0.04;
      const k = 0.22 + lv * 0.95 + flutter;
      sacs.forEach((s) => s.scale.set(sacBase.x * k, sacBase.y * k, sacBase.z * k));
      torso.scale.set(torsoBase.x, torsoBase.y * (1 - lv * 0.12 + Math.sin(t * 1.4) * 0.015), torsoBase.z * (1 - lv * 0.05));
      const blink = Math.sin(t * 0.8) > 0.985 ? 0.15 : 1;
      eyes.forEach((e) => { e.scale.y = blink; });
    },
  };
}

// ---------------------------------------------------------------- insects
interface I { kind: 'cricket' | 'katydid' | 'cicada'; body: string; dark: string; wing: string }
function insect(c: I): Rig {
  const root = new T.Group();
  const bm = mat(c.body), dm = mat(c.dark);
  const wingM = c.kind === 'cicada'
    ? new T.MeshStandardMaterial({ color: c.wing, transparent: true, opacity: 0.35, roughness: 0.15, side: T.DoubleSide, depthWrite: false })
    : mat(c.wing, { side: T.DoubleSide });
  const cic = c.kind === 'cicada';
  const head = put(root, ell(0.22, 0.22, cic ? 0.36 : 0.24, bm), 0.95, 0.42);
  for (const sz of SIDES) put(root, ell(0.08, 0.09, 0.08, mat(cic ? '#7a2e1e' : '#0a0a0a', { roughness: 0.2 }), 7), 1.0, 0.5, sz * (cic ? 0.34 : 0.17));
  put(root, ell(cic ? 0.4 : 0.32, cic ? 0.3 : 0.23, cic ? 0.36 : 0.3, bm), 0.6, 0.43);
  const abdomen = put(root, ell(cic ? 0.55 : 0.78, cic ? 0.28 : 0.22, cic ? 0.32 : 0.3, cic ? bm : dm), cic ? -0.3 : -0.15, 0.38);
  const abBase = abdomen.scale.clone();
  const antennae: T.Group[] = [];
  if (!cic) for (const sz of SIDES) {
    const a = pivot(root, 1.1, 0.55, sz * 0.08);
    const L = c.kind === 'katydid' ? 1.6 : 1.1;
    a.add(tube([[0, 0, 0], [0.3 * L, 0.35, sz * 0.2], [-0.1 * L, 0.75, sz * 0.55 * L], [-0.9 * L, 0.7, sz * 0.9 * L], [-1.6 * L, 0.35, sz * 1.1 * L]], 0.012, dm, 40, 4));
    antennae.push(a);
  }
  const wings: T.Group[] = [];
  for (const sz of SIDES) {
    const w = pivot(root, 0.55, cic ? 0.62 : 0.6, sz * 0.03);
    const len = cic ? 1.7 : c.kind === 'katydid' ? 1.55 : 1.15;
    const g = c.kind === 'cricket' ? new T.BoxGeometry(len, 0.018, 0.3) : new T.SphereGeometry(1, 10, 6);
    if (c.kind === 'cricket') g.translate(-len / 2, 0, sz * 0.15);
    const wing = mesh(g, wingM);
    if (c.kind !== 'cricket') { wing.scale.set(len / 2, 0.02, cic ? 0.3 : 0.26); wing.position.set(-len / 2, 0, sz * 0.16); }
    w.add(wing);
    w.rotation.x = sz * (c.kind === 'cricket' ? 0.05 : 0.6);
    wings.push(w);
  }
  const legs: T.Group[] = [];
  for (const sz of SIDES) {
    for (const [x, len] of [[0.75, 0.5], [0.5, 0.52]] as const) {
      const l = pivot(root, x, 0.32, sz * 0.15); l.rotation.set(sz * 0.7, 0, x > 0.6 ? -0.3 : 0.25);
      l.add(limb(0.03, 0.022, len, dm)); legs.push(l);
    }
    const femur = pivot(root, 0.3, 0.38, sz * 0.27);
    femur.rotation.set(sz * 0.15, 0, 2.55);
    femur.add(limb(0.09, 0.04, cic ? 0.45 : 0.85, cic ? dm : bm));
    const tib = pivot(femur, 0, cic ? -0.45 : -0.85, 0); tib.rotation.z = -2.2;
    tib.add(limb(0.03, 0.02, cic ? 0.4 : 0.95, dm));
  }
  if (!cic) for (const sz of SIDES) { const ce = pivot(root, -0.88, 0.38, sz * 0.08); ce.rotation.set(sz * 0.4, 0, 1.75); ce.add(stalk(0.004, 0.02, 0.35, dm)); }
  void head;
  const mouth = put(root, new T.Object3D(), cic ? -0.3 : 0.1, 0.8);
  return {
    root, mouth,
    update(t, lv, hi) {
      const drive = Math.max(lv, hi);
      wings.forEach((w, i) => {
        const sz = i ? -1 : 1;
        if (c.kind === 'cricket') { w.rotation.z = -(0.04 + Math.min(1, drive * 1.6) * 0.6); w.rotation.y = sz * (0.04 + Math.sin(t * 140) * 0.09 * drive); }
        else if (c.kind === 'katydid') { w.rotation.x = sz * (0.6 + Math.sin(t * 120) * 0.08 * drive); }
        else w.rotation.x = sz * (0.6 + drive * 0.06);
      });
      if (cic) abdomen.scale.set(abBase.x * (1 + Math.sin(t * 110) * 0.05 * drive), abBase.y * (1 + drive * 0.1), abBase.z * (1 + Math.sin(t * 110) * 0.06 * drive));
      antennae.forEach((a, i) => { a.rotation.y = Math.sin(t * 1.3 + i * 1.7) * 0.12; a.rotation.z = Math.sin(t * 0.9 + i) * 0.06; });
      legs.forEach((l, i) => { l.rotation.y = Math.sin(t * 0.7 + i) * 0.03; });
    },
  };
}

// ---------------------------------------------------------------- lizards
interface L { skin: string; belly: string; head?: string; len: number; tail: number; dewlap?: string; crest?: boolean; tongue?: boolean; bob?: boolean }
function lizard(l: L): Rig {
  const root = new T.Group();
  const sm = mat(l.skin), bm = mat(l.belly), hm = mat(l.head ?? l.skin);
  const body = pivot(root, 0, 0.3, 0);
  put(body, ell(0.72 * l.len, 0.2, 0.28, sm));
  put(body, ell(0.6 * l.len, 0.12, 0.24, bm), 0, -0.08);
  if (l.crest) for (let i = 0; i < 9; i++) put(body, cone(0.03, 0.1 - i * 0.008, sm, 4), 0.55 * l.len - i * 0.13, 0.17);
  const head = pivot(body, 0.72 * l.len, 0.05, 0);
  put(head, ell(0.3, 0.16, 0.18, hm), 0.2);
  put(head, ell(0.2, 0.1, 0.12, hm), 0.43, -0.03);
  for (const sz of SIDES) put(head, ell(0.04, 0.04, 0.03, mat('#080808', { roughness: 0.2 }), 6), 0.33, 0.07, sz * 0.13);
  if (l.dewlap) put(head, ell(0.13, 0.1, 0.035, mat(l.dewlap)), 0.18, -0.16);
  let tongue: T.Group | null = null;
  if (l.tongue) { tongue = pivot(head, 0.6, -0.04, 0); const tg = new T.CylinderGeometry(0.012, 0.012, 0.3, 4); tg.rotateZ(Math.PI / 2); tg.translate(0.15, 0, 0); tongue.add(mesh(tg, mat('#b23a48'))); }
  const tail: T.Group[] = [];
  let at: T.Object3D = pivot(body, -0.68 * l.len, 0, 0);
  const segL = l.tail / 7;
  for (let i = 0; i < 7; i++) {
    const j = pivot(at, i ? -segL : 0, i ? -0.01 : 0, 0);
    const g = new T.CylinderGeometry(0.15 * (1 - i / 7.5), 0.15 * (1 - (i + 1) / 7.5) + 0.01, segL * 1.04, 6); g.rotateZ(Math.PI / 2); g.translate(-segL / 2, 0, 0);
    j.add(mesh(g, sm)); tail.push(j); at = j;
  }
  for (const x of [0.45 * l.len, -0.45 * l.len]) for (const sz of SIDES) {
    const hip = pivot(body, x, -0.05, sz * 0.22); hip.rotation.x = sz * 1.25;
    hip.add(limb(0.06, 0.05, 0.25, sm));
    const knee = pivot(hip, 0, -0.25, 0); knee.rotation.x = -sz * 1.25;
    knee.add(limb(0.05, 0.04, 0.25, sm));
    put(knee, ell(0.09, 0.02, 0.07, sm, 6), 0.04, -0.26);
  }
  const mouth = put(head, new T.Object3D(), 0.6, 0);
  return {
    root, mouth,
    update(t) {
      const bob = l.bob ? Math.max(0, Math.sin(t * 2.4)) ** 6 * (Math.sin(t * 0.35) > 0.2 ? 1 : 0) : 0;
      head.rotation.z = -0.05 + bob * 0.35;
      body.position.y = 0.3 + bob * 0.05;
      head.rotation.y = Math.sin(t * 0.3) * 0.25;
      tail.forEach((j, i) => { j.rotation.y = Math.sin(t * 1.1 - i * 0.5) * 0.08; });
      if (tongue) tongue.scale.x = Math.max(0, Math.sin(t * 3)) ** 3 * (Math.sin(t * 0.45) > 0 ? 1 : 0) + 0.001;
    },
  };
}

// ---------------------------------------------------------------- snakes
interface S { skin: string; belly: string; hood?: boolean; blotch?: string; spectacle?: string }
function snake(s: S): Rig {
  const root = new T.Group();
  const sm = mat(s.skin);
  const pts: [number, number, number][] = [];
  for (let i = 0; i <= 30; i++) { const a = i * 0.36, r = 1.25 - i * 0.026; pts.push([Math.cos(a) * r, 0.12, Math.sin(a) * r]); }
  root.add(tube(pts, 0.12, sm, 180, 8));
  const end = pts[pts.length - 1]!;
  put(root, cone(0.12, 0.35, sm, 6), pts[0]![0], 0.12, pts[0]![2]).rotation.x = Math.PI / 2;
  if (s.blotch) {
    const curve = new T.CatmullRomCurve3(pts.map((p) => new T.Vector3(...p)));
    const bm = mat(s.blotch);
    for (let i = 1; i < 26; i++) { const p = curve.getPointAt(i / 26); put(root, ell(0.08, 0.06, 0.08, bm, 6), p.x, p.y + 0.08, p.z); }
  }
  const neck: T.Group[] = [];
  let at: T.Object3D = pivot(root, end[0], 0.12, end[2]);
  const n = s.hood ? 7 : 6;
  for (let i = 0; i < n; i++) {
    const j = pivot(at, 0, i ? 0.17 : 0, 0);
    j.rotation.z = i === 0 ? -0.15 : 0.04;
    j.add(stalk(0.11, 0.12, 0.18, sm));
    neck.push(j); at = j;
  }
  const head = pivot(at, 0, 0.17, 0); head.rotation.z = -Math.PI / 2 + 0.2;
  put(head, ell(0.24, 0.1, 0.15, sm), 0.12, 0);
  for (const sz of SIDES) put(head, ell(0.03, 0.03, 0.03, mat('#060606', { roughness: 0.2 }), 6), 0.2, 0.05, sz * 0.11);
  if (s.hood) {
    const hood = pivot(neck[n - 3]!, 0, 0.0, 0);
    put(hood, ell(0.05, 0.36, 0.34, sm), -0.04, 0.2);
    if (s.spectacle) { const sp = mat(s.spectacle); for (const sz of SIDES) put(hood, ell(0.02, 0.07, 0.07, sp, 8), -0.085, 0.28, sz * 0.09); }
  }
  const tongue = pivot(head, 0.36, -0.03, 0);
  const tg = new T.CylinderGeometry(0.01, 0.01, 0.22, 4); tg.rotateZ(Math.PI / 2); tg.translate(0.11, 0, 0);
  tongue.add(mesh(tg, mat('#b23a48')));
  const mouth = put(head, new T.Object3D(), 0.4, 0);
  return {
    root, mouth,
    update(t) {
      neck.forEach((j, i) => { if (i) { j.rotation.x = Math.sin(t * 0.9 + i * 0.5) * 0.05; j.rotation.z = 0.04 + Math.sin(t * 0.7 + i * 0.4) * 0.03; } });
      head.rotation.y = Math.sin(t * 0.5) * 0.3;
      tongue.scale.x = Math.max(0, Math.sin(t * 6)) ** 2 * (Math.sin(t * 0.8) > 0.3 ? 1 : 0) + 0.001;
    },
  };
}

// ---------------------------------------------------------------- monkeys (seated)
interface P { fur: string; face: string; ruff?: string; dark: string; tail: number }
function primate(p: P): Rig {
  const root = new T.Group();
  const fm = mat(p.fur), face = mat(p.face), dm = mat(p.dark);
  const torso = put(root, ell(0.34, 0.5, 0.32, fm), 0.0, 0.62);
  torso.rotation.z = -0.18;
  const chest = put(root, ell(0.3, 0.3, 0.34, fm), 0.12, 0.9);
  const chestBase = chest.scale.clone();
  const neck = pivot(root, 0.16, 1.12, 0);
  const head = pivot(neck, 0.04, 0.14, 0);
  put(head, ell(0.27, 0.26, 0.25, fm));
  if (p.ruff) put(head, ell(0.29, 0.29, 0.3, mat(p.ruff)), -0.05, 0.02);
  put(head, ell(0.13, 0.17, 0.17, face), 0.17, -0.02);
  put(head, ell(0.1, 0.08, 0.11, face), 0.27, -0.1);
  put(head, ell(0.08, 0.03, 0.18, dm), 0.24, 0.1);
  for (const sz of SIDES) { put(head, ell(0.035, 0.035, 0.03, mat('#120c08', { roughness: 0.2 }), 6), 0.27, 0.04, sz * 0.07); put(head, ell(0.03, 0.07, 0.06, face, 6), 0, 0.03, sz * 0.27); }
  const jaw = pivot(head, 0.18, -0.15, 0);
  put(jaw, ell(0.1, 0.04, 0.09, face), 0.07);
  const arms: T.Group[] = [];
  for (const sz of SIDES) {
    const sh = pivot(root, 0.2, 1.0, sz * 0.3); sh.rotation.set(sz * 0.08, 0, 0.32);
    sh.add(limb(0.08, 0.065, 0.45, fm));
    const el = pivot(sh, 0, -0.45, 0); el.rotation.z = -0.25;
    el.add(limb(0.065, 0.055, 0.45, fm));
    put(el, ell(0.08, 0.04, 0.07, dm, 6), 0.03, -0.47);
    arms.push(sh);
    put(root, ell(0.32, 0.13, 0.14, fm), 0.18, 0.2, sz * 0.2).rotation.y = sz * 0.2;
    put(root, ell(0.1, 0.22, 0.1, fm), 0.45, 0.16, sz * 0.25);
    put(root, ell(0.17, 0.04, 0.08, dm, 6), 0.55, 0.03, sz * 0.27);
  }
  const tailG = pivot(root, -0.3, 0.28, 0);
  const L = p.tail;
  tailG.add(tube([[0, 0, 0], [-0.4 * L, -0.22, 0.1], [-0.8 * L, -0.24, 0.35 * L], [-0.9 * L, -0.2, 0.75 * L], [-0.6 * L, -0.15, 1.0 * L]], 0.05, fm, 40, 6));
  const mouth = put(head, new T.Object3D(), 0.35, -0.12);
  return {
    root, mouth,
    update(t, lv) {
      neck.rotation.z = lv * 0.45 + Math.sin(t * 0.5) * 0.03;
      head.rotation.y = Math.sin(t * 0.33) * 0.5 * (1 - lv);
      jaw.rotation.z = -(0.02 + lv * 0.6);
      chest.scale.set(chestBase.x * (1 + lv * 0.06), chestBase.y * (1 + Math.sin(t * 1.6) * 0.02 + lv * 0.08), chestBase.z * (1 + lv * 0.06));
      arms.forEach((a, i) => { a.rotation.z = 0.32 + Math.sin(t * 0.8 + i) * 0.02; });
      tailG.rotation.y = Math.sin(t * 0.6) * 0.15;
    },
  };
}

// ---------------------------------------------------------------- catalogue
export function build(plan: Plan): Rig {
  switch (plan) {
    case 'frog': return frog({ skin: '#7b8f3c', belly: '#d9d2a8', sac: '#ece4c4', spots: '#4f5e25', eye: '#c69a3e' });
    case 'toad': return frog({ skin: '#7a5a3a', belly: '#cdb98f', sac: '#e2cfa0', warts: '#5b4129', eye: '#b8782e' });
    case 'bullfrog': return frog({ skin: '#7a8a3a', belly: '#e8e0b8', sac: '#4f7fd0', spots: '#3e4a1f', paired: true, eye: '#b98a34' });
    case 'cricket': return insect({ kind: 'cricket', body: '#5a4330', dark: '#33261b', wing: '#7a5a3c' });
    case 'katydid': return insect({ kind: 'katydid', body: '#6f9a3a', dark: '#4c6d26', wing: '#7fae45' });
    case 'cicada': return insect({ kind: 'cicada', body: '#4a5a3a', dark: '#2b3322', wing: '#cfe3d6' });
    case 'deer': return quadruped({ len: 1.9, h: 0.85, girth: 0.72, leg: 1.05, legR: 0.07, neck: 0.75, neckR: 0.17, neckAngle: 0.45, head: 0.42, snout: 0.38, ear: 0.3, tail: 0.3, tailR: 0.06, tailDroop: -0.35, coat: '#5b4532', dark: '#1d1611', light: '#7b634a', antlers: 'sambar' });
    case 'muntjac': return quadruped({ len: 1.25, h: 0.6, girth: 0.5, leg: 0.7, legR: 0.05, neck: 0.45, neckR: 0.11, neckAngle: 0.6, head: 0.32, snout: 0.26, ear: 0.2, tail: 0.22, tailR: 0.05, tailDroop: -0.4, coat: '#9a5a2c', dark: '#24160c', light: '#d8b895', antlers: 'muntjac' });
    case 'gaur': return quadruped({ len: 2.4, h: 1.25, girth: 1.0, leg: 0.95, legR: 0.11, neck: 0.35, neckR: 0.35, neckAngle: 1.05, head: 0.55, snout: 0.35, ear: 0.25, tail: 0.75, tailR: 0.05, tailDroop: -0.15, coat: '#2b211b', dark: '#120d0a', light: '#3a2d24', sock: '#d9cfb8', horns: 'gaur', hump: 1.2, callHead: 0.25 });
    case 'tahr': return quadruped({ len: 1.5, h: 0.8, girth: 0.68, leg: 0.75, legR: 0.07, neck: 0.4, neckR: 0.18, neckAngle: 0.7, head: 0.38, snout: 0.26, ear: 0.18, tail: 0.18, tailR: 0.05, tailDroop: -0.5, coat: '#4d4037', dark: '#1a1512', light: '#8c7a68', horns: 'tahr' });
    case 'boar': return quadruped({ len: 1.6, h: 0.85, girth: 0.72, leg: 0.48, legR: 0.07, neck: 0.15, neckR: 0.32, neckAngle: 1.25, head: 0.48, snout: 0.5, ear: 0.2, tail: 0.3, tailR: 0.03, tailDroop: -0.1, coat: '#3a3029', dark: '#15110e', light: '#4b3f35', tusks: 'boar', hump: 0.6, callHead: 0.2 });
    case 'elephant': return quadruped({ len: 2.7, h: 1.55, girth: 1.4, leg: 1.2, legR: 0.22, neck: 0.1, neckR: 0.6, neckAngle: 1.2, head: 0.95, snout: 0.2, ear: 0.95, tail: 0.8, tailR: 0.05, tailDroop: -0.1, coat: '#5d5a57', dark: '#2a2826', light: '#6a6764', trunk: true, tusks: 'elephant', bigEars: true, callHead: 0.35 });
    case 'tiger': return quadruped({ len: 2.1, h: 0.75, girth: 0.68, leg: 0.68, legR: 0.1, neck: 0.3, neckR: 0.25, neckAngle: 0.95, head: 0.48, snout: 0.22, ear: 0.13, tail: 1.1, tailR: 0.06, tailDroop: -0.45, coat: '#c7742f', dark: '#141110', light: '#eee2cc', stripes: '#1b1612', callHead: 0.35 });
    case 'civet': return quadruped({ len: 1.3, h: 0.42, girth: 0.4, leg: 0.32, legR: 0.05, neck: 0.25, neckR: 0.12, neckAngle: 0.95, head: 0.3, snout: 0.3, ear: 0.12, tail: 1.0, tailR: 0.06, tailDroop: -0.25, coat: '#6b6258', dark: '#151311', light: '#857b70', mask: '#1c1a18' });
    case 'canid': return quadruped({ len: 1.4, h: 0.6, girth: 0.5, leg: 0.6, legR: 0.06, neck: 0.35, neckR: 0.15, neckAngle: 0.8, head: 0.36, snout: 0.34, ear: 0.22, tail: 0.6, tailR: 0.09, tailDroop: -0.3, coat: '#a5532a', dark: '#1d120c', light: '#e1c7a6', callHead: 0.5 });
    case 'squirrel': return quadruped({ len: 0.9, h: 0.42, girth: 0.38, leg: 0.22, legR: 0.045, neck: 0.12, neckR: 0.12, neckAngle: 0.9, head: 0.3, snout: 0.14, ear: 0.1, tail: 1.0, tailR: 0.1, tailDroop: 0, coat: '#6d6457', dark: '#1d1915', light: '#c9bda6', bushy: true, backStripes: '#e6dccb', callHead: 0.3 });
    case 'giant_squirrel': return quadruped({ len: 1.1, h: 0.48, girth: 0.44, leg: 0.26, legR: 0.055, neck: 0.12, neckR: 0.14, neckAngle: 0.9, head: 0.34, snout: 0.15, ear: 0.12, tail: 1.3, tailR: 0.12, tailDroop: 0, coat: '#5b2418', dark: '#120a08', light: '#d9c39b', bushy: true, callHead: 0.3 });
    case 'macaque': return primate({ fur: '#8a6f55', face: '#d4a48c', dark: '#3d2e22', tail: 1.0 });
    case 'langur': return primate({ fur: '#1c1a19', face: '#262322', ruff: '#a5865c', dark: '#0c0b0a', tail: 1.4 });
    case 'lizard': return lizard({ skin: '#8c7a4a', belly: '#c9b98c', head: '#b5532e', len: 0.9, tail: 2.0, dewlap: '#c2412d', crest: true, bob: true });
    case 'monitor': return lizard({ skin: '#6b6656', belly: '#a69f86', len: 1.3, tail: 2.2, tongue: true });
    case 'skink': return lizard({ skin: '#6a4b2c', belly: '#c0a27a', len: 0.85, tail: 1.3 });
    case 'snake': return snake({ skin: '#7a6a3e', belly: '#c9b98c', blotch: '#3d2f1c' });
    case 'cobra': return snake({ skin: '#6b5236', belly: '#c9b48a', hood: true, spectacle: '#e6dcc0' });
  }
}

/** Fit any rig into the same footprint so tiny crickets and big gaur fill the stage alike. */
export function fit(rig: Rig, size = 2.6) {
  const holder = new T.Group();
  holder.add(rig.root);
  const box = new T.Box3().setFromObject(rig.root);
  const dim = box.getSize(new T.Vector3());
  const s = size / Math.max(dim.x, dim.y * 1.25, dim.z);
  const c = box.getCenter(new T.Vector3());
  rig.root.position.set(-c.x, -box.min.y, -c.z);
  holder.scale.setScalar(s);
  return holder;
}

/** Grey see-through version for unfamiliar or ambiguous sounds: a group shape, not an identification. */
export function ghost(root: T.Object3D) {
  const fill = new T.MeshStandardMaterial({ color: '#aab6c2', transparent: true, opacity: 0.16, depthWrite: false, flatShading: true });
  const wire = new T.MeshBasicMaterial({ color: '#c9d4de', wireframe: true, transparent: true, opacity: 0.28 });
  const meshes: T.Mesh[] = [];
  root.traverse((o) => { if (o instanceof T.Mesh) meshes.push(o); });
  for (const m of meshes) { m.material = fill; m.castShadow = false; m.add(new T.Mesh(m.geometry, wire)); }
}
