// Stylised animals, drawn as holograms by the stage (see holo.ts). +x is forward, y is up, feet on y = 0.
// Bodies, limbs, necks and tails are smooth swept surfaces ("lofts"): one continuous shape per part, with real joints,
// so the hologram reads as one animal instead of a pile of spheres. Fine detail (stripes, wing veins, toes, the frog's
// mouth line, the cobra's hood mark) is drawn as glowing strokes. Each rig exposes update(t, level, high) so the body
// moves with the live sound.
import * as T from 'three';
import type { Plan } from './bodyplan';

export interface Rig { root: T.Group; mouth: T.Object3D; update: (t: number, lv: number, hi: number) => void }
type V = [number, number, number];

// the hologram replaces every material, so one plain material is enough while building
const BASE = new T.MeshBasicMaterial();
const SIDES = [1, -1] as const;
const v3 = (p: V) => new T.Vector3(p[0], p[1], p[2]);
function pivot(parent: T.Object3D, x = 0, y = 0, z = 0) { const g = new T.Group(); g.position.set(x, y, z); parent.add(g); return g; }
function put<O extends T.Object3D>(parent: T.Object3D, o: O, x = 0, y = 0, z = 0): O { o.position.set(x, y, z); parent.add(o); return o; }
/** a smooth ellipsoid (small parts: eyes, noses, hooves, glands) with a light grid of its own, fewer lines when tiny */
function ell(rx: number, ry: number, rz: number, seg = 18) {
  const m = new T.Mesh(new T.SphereGeometry(1, seg, Math.round(seg * 0.7)), BASE);
  m.scale.set(rx, ry, rz);
  const tiny = Math.max(rx, ry, rz) < 0.07, lats = tiny ? [0] : [-0.6, 0, 0.6], longs = tiny ? 4 : 8, wire: number[] = [], dots: number[] = [];
  const pt = (y: number, u: number) => { const r = Math.sqrt(1 - y * y); return [Math.cos(u) * r, y, Math.sin(u) * r]; };
  for (const y of lats) for (let i = 0; i < 24; i++) wire.push(...pt(y, (i / 24) * Math.PI * 2), ...pt(y, ((i + 1) / 24) * Math.PI * 2));
  for (let j = 0; j < longs; j++) {
    const u = (j / longs) * Math.PI * 2;
    for (let i = 0; i < 12; i++) wire.push(...pt(-1 + (i / 12) * 2, u), ...pt(-1 + ((i + 1) / 12) * 2, u));
    for (const y of lats) dots.push(...pt(y, u));
  }
  m.userData.wire = new T.BufferGeometry().setAttribute('position', new T.Float32BufferAttribute(wire, 3));
  m.userData.dots = new T.BufferGeometry().setAttribute('position', new T.Float32BufferAttribute(dots, 3));
  return m;
}

/** Catmull-Rom through evenly spaced keys, t in 0..1 */
function interp(keys: number[], t: number) {
  if (keys.length === 1) return keys[0]!;
  const f = Math.min(0.9999, Math.max(0, t)) * (keys.length - 1), i = Math.floor(f), s = f - i;
  const p0 = keys[Math.max(0, i - 1)]!, p1 = keys[i]!, p2 = keys[i + 1]!, p3 = keys[Math.min(keys.length - 1, i + 2)]!;
  return 0.5 * (2 * p1 + (-p0 + p2) * s + (2 * p0 - 5 * p1 + 4 * p2 - p3) * s * s + (-p0 + 3 * p1 - 3 * p2 + p3) * s * s * s);
}

interface LoftOpts {
  /** the cross-section's first axis is the part of `ref` square to the spine (default: up) */
  ref?: V;
  radial?: number;
  /** rings per unit of length */
  density?: number;
  /** dome length at the start and end, as a share of the radius (0 = open) */
  cap?: [number, number];
  /** draw every nth ring and every nth line along the length in the wire grid */
  ringEvery?: number; longEvery?: number;
}
/**
 * A smooth body swept along `spine`: an ellipse with half-axes ry (along ref) and rz (sideways) at each spine point,
 * blended between points. Returns a mesh whose userData carries a clean wire grid (rings + lines along the length)
 * and the grid's crossing points, which the hologram draws instead of every triangle edge.
 */
function loft(spine: V[], ry: number[], rz: number[] = ry, o: LoftOpts = {}): T.Mesh {
  const curve = new T.CatmullRomCurve3(spine.map(v3), false, 'centripetal');
  const radial = o.radial ?? 18;
  const n = Math.max(6, Math.round(curve.getLength() * (o.density ?? 30)));
  const ref = v3(o.ref ?? [0, 1, 0]);
  type Ring = { p: T.Vector3; h: T.Vector3; w: T.Vector3; a: number; b: number; main: boolean };
  const rings: Ring[] = [];
  for (let i = 0; i <= n; i++) {
    const t = curve.getUtoTmapping(i / n, 0);
    const p = curve.getPoint(t), tg = curve.getTangent(t).normalize();
    let h = ref.clone().addScaledVector(tg, -ref.dot(tg));
    if (h.lengthSq() < 1e-6) h = new T.Vector3(1, 0, 0).addScaledVector(tg, -tg.x);
    h.normalize();
    rings.push({ p, h, w: new T.Vector3().crossVectors(tg, h).normalize(), a: Math.max(1e-3, interp(ry, t)), b: Math.max(1e-3, interp(rz, t)), main: true });
  }
  const dome = (end: Ring, dir: T.Vector3, k: number) => Array.from({ length: 5 }, (_, j) => {
    const th = ((j + 1) / 5) * Math.PI / 2, s = Math.cos(th);
    return { ...end, p: end.p.clone().addScaledVector(dir, Math.sin(th) * Math.min(end.a, end.b) * k), a: end.a * s + 1e-4, b: end.b * s + 1e-4, main: false };
  });
  const [c0, c1] = o.cap ?? [1, 1];
  const all = [
    ...(c0 ? dome(rings[0]!, curve.getTangent(0).normalize().negate(), c0).reverse() : []),
    ...rings,
    ...(c1 ? dome(rings[n]!, curve.getTangent(1).normalize(), c1) : []),
  ];
  const pos = new Float32Array(all.length * radial * 3);
  all.forEach((r, i) => {
    for (let j = 0; j < radial; j++) {
      const ang = (j / radial) * Math.PI * 2, c = Math.cos(ang) * r.a, s = Math.sin(ang) * r.b, k = (i * radial + j) * 3;
      pos[k] = r.p.x + r.h.x * c + r.w.x * s; pos[k + 1] = r.p.y + r.h.y * c + r.w.y * s; pos[k + 2] = r.p.z + r.h.z * c + r.w.z * s;
    }
  });
  const idx: number[] = [];
  for (let i = 0; i < all.length - 1; i++) for (let j = 0; j < radial; j++) {
    const a = i * radial + j, b = i * radial + ((j + 1) % radial), c = a + radial, d = b + radial;
    idx.push(a, b, c, b, d, c);
  }
  const g = new T.BufferGeometry();
  g.setAttribute('position', new T.BufferAttribute(pos, 3));
  g.setIndex(idx);
  g.computeVertexNormals();

  // the wire grid: every nth main ring, and every nth line along the length (domes included, so the ends close)
  const at = (i: number, j: number) => [pos[(i * radial + j) * 3]!, pos[(i * radial + j) * 3 + 1]!, pos[(i * radial + j) * 3 + 2]!];
  const wire: number[] = [], dots: number[] = [];
  const re = o.ringEvery ?? 3, le = o.longEvery ?? Math.max(1, Math.round(radial / 8));
  const first = c0 ? 5 : 0;
  for (let i = first; i <= first + n; i += re) for (let j = 0; j < radial; j++) {
    wire.push(...at(i, j), ...at(i, (j + 1) % radial));
    if (j % le === 0) dots.push(...at(i, j));
  }
  for (let j = 0; j < radial; j += le) for (let i = 0; i < all.length - 1; i++) wire.push(...at(i, j), ...at(i + 1, j));
  const m = new T.Mesh(g, BASE);
  m.userData.wire = new T.BufferGeometry().setAttribute('position', new T.Float32BufferAttribute(wire, 3));
  m.userData.dots = new T.BufferGeometry().setAttribute('position', new T.Float32BufferAttribute(dots, 3));
  return m;
}

/** fine glowing lines (stripes, veins, toes): each item is a polyline, smoothed */
function strokes(lines: V[][], smooth = 6) {
  const out: number[] = [];
  for (const l of lines) {
    const pts = l.length > 2 ? new T.CatmullRomCurve3(l.map(v3), false, 'centripetal').getPoints((l.length - 1) * smooth) : l.map(v3);
    for (let i = 0; i < pts.length - 1; i++) out.push(pts[i]!.x, pts[i]!.y, pts[i]!.z, pts[i + 1]!.x, pts[i + 1]!.y, pts[i + 1]!.z);
  }
  const s = new T.LineSegments(new T.BufferGeometry().setAttribute('position', new T.Float32BufferAttribute(out, 3)), new T.LineBasicMaterial());
  s.userData.stroke = true;
  return s;
}

/** a bent tapering limb or horn from a list of points */
const limb = (path: V[], r: number[], o: LoftOpts = {}) => loft(path, r, r.map((x) => x * 0.86), { ref: [1, 0, 0], radial: 12, cap: [0.6, 0.5], ringEvery: 2, ...o });

// ---------------------------------------------------------------- four-legged mammals
interface Q {
  len: number; h: number; girth: number; leg: number; legR: number;
  neck: number; neckR: number; neckAngle: number; head: number; snout: number; ear: number;
  tail: number; tailR: number; tailHang: number; tailCurl?: number;
  feet?: 'hoof' | 'paw' | 'pillar';
  antlers?: 'sambar' | 'muntjac'; horns?: 'gaur' | 'tahr'; trunk?: boolean; tusks?: 'elephant' | 'boar';
  hump?: number; stripes?: boolean; bushy?: boolean; bigEars?: boolean; backStripes?: boolean; spots?: boolean; callHead?: number;
}
function quadruped(q: Q): Rig {
  const root = new T.Group();
  const L = q.len, Hh = q.h, G = q.girth, hump = q.hump ?? 0;
  const baseY = q.leg + Hh * 0.45;
  const body = pivot(root, 0, baseY, 0);
  // one torso from rump to brisket: rounder at the haunch and chest, a slight waist, a hump over the withers
  const torso = put(body, loft(
    [[-0.5 * L, 0.05 * Hh, 0], [-0.34 * L, 0.06 * Hh, 0], [-0.04 * L, -0.02 * Hh, 0], [0.2 * L, (0.03 + hump * 0.12) * Hh, 0], [0.45 * L, 0.04 * Hh, 0]],
    [0.32 * Hh, 0.48 * Hh, 0.45 * Hh, (0.5 + hump * 0.16) * Hh, 0.36 * Hh],
    [0.3 * G, 0.48 * G, 0.5 * G, 0.48 * G, 0.34 * G], { cap: [0.85, 0.9], radial: 20, ringEvery: q.stripes || q.spots ? 7 : 3 }));
  const torsoBase = torso.scale.clone();
  const surf = (x: number, a: number, sz: number, lift = 1.1): V => {
    // a point on the torso surface at length x and angle a from the top (approximate profile)
    const k = Math.sqrt(Math.max(0.08, 1 - (2 * x / L) ** 2));
    return [x, 0.02 * Hh + Math.cos(a) * 0.47 * Hh * k * lift, sz * Math.sin(a) * 0.48 * G * k * lift];
  };
  const marks: V[][] = [];
  // stripes: zig-zag double lines from the spine down the flank, so they read as bands, not as the body's grid
  if (q.stripes) for (let i = 0; i < 11; i++) for (const sz of SIDES) for (const off of [0, 0.014 * L]) {
    const x = -0.42 * L + i * 0.082 * L + off, len = 6 + (i % 3);
    marks.push(Array.from({ length: len }, (_, k) => surf(x + (k % 2 ? 0.03 : -0.01) * L * (1 - k / (len + 2)), 0.08 + k * 0.2, sz)));
  }
  if (q.backStripes) for (const a of [0, 0.32, -0.32]) marks.push(Array.from({ length: 7 }, (_, k) => surf(-0.36 * L + k * 0.12 * L, Math.abs(a), a < 0 ? -1 : 1, 1.12)));
  if (q.spots) for (let i = 0; i < 14; i++) for (const sz of SIDES) {
    const x = -0.35 * L + (i % 7) * 0.11 * L, a = 0.55 + Math.floor(i / 7) * 0.45, c = surf(x, a, sz);
    marks.push(Array.from({ length: 7 }, (_, k) => { const u = (k / 6) * Math.PI * 2; return [c[0] + Math.cos(u) * 0.025 * L, c[1] + Math.sin(u) * 0.03 * Hh, c[2]] as V; }));
  }
  if (marks.length) body.add(strokes(marks, 3));

  const legs: T.Group[] = [];
  const shoulderY = -0.1 * Hh, R = baseY + shoulderY, r = q.legR;
  for (const front of [true, false]) for (const sz of SIDES) {
    const p = pivot(body, (front ? 0.3 : -0.32) * L, shoulderY, sz * G * 0.24);
    if (q.feet === 'pillar') p.add(limb([[0, 0.2 * R, 0], [0, -0.45 * R, 0], [0, -R, 0]], [r * 1.5, r * 1.12, r * 1.25], { cap: [0.6, 0] }));
    else if (front) p.add(limb([[0, 0.06 * R, 0], [0.03 * R, -0.3 * R, 0], [-0.01 * R, -0.62 * R, 0], [0.01 * R, -0.9 * R, 0], [0.05 * R, -R, 0]], [r * 2.1, r * 1.55, r * 1.0, r * 0.8, r * 0.95], { cap: [0.6, 0] }));
    else p.add(limb([[0, 0.08 * R, 0], [0.12 * R, -0.28 * R, 0], [-0.1 * R, -0.56 * R, 0], [-0.03 * R, -0.9 * R, 0], [0.02 * R, -R, 0]], [r * 2.7, r * 2.05, r * 0.95, r * 0.8, r * 0.95], { cap: [0.6, 0] }));
    if (q.feet === 'paw') put(p, ell(r * 1.7, r * 0.6, r * 1.25), (front ? 0.07 : 0.04) * R + r * 0.6, -R + r * 0.55);
    else if (q.feet === 'pillar') put(p, ell(r * 1.35, r * 0.35, r * 1.35), 0, -R + r * 0.3);
    else put(p, ell(r * 1.1, r * 0.75, r * 0.95, 8), (front ? 0.05 : 0.02) * R + r * 0.3, -R + r * 0.7);
    legs.push(p);
  }

  const neck = pivot(body, 0.36 * L, 0.16 * Hh, 0);
  neck.rotation.z = -q.neckAngle;
  if (q.neck > 0.05) neck.add(loft([[0, -0.3 * q.neck - 0.08 * Hh, 0], [0, 0.4 * q.neck, 0], [0, q.neck, 0]],
    [q.neckR * 1.7, q.neckR * 1.2, q.neckR], [q.neckR * 1.3, q.neckR * 1.05, q.neckR * 0.88], { ref: [1, 0, 0], radial: 16, cap: [0.5, 0.6] }));
  const head = pivot(neck, 0, q.neck, 0);
  const headZ = q.neckAngle - 0.3;
  head.rotation.z = headZ;
  const H = q.head, S = q.snout, tip = H * 0.4 + S * 0.85;
  // skull to nose in one piece: domed brow, a tapering muzzle
  head.add(loft([[-0.42 * H, 0.04 * H, 0], [-0.04 * H, 0.07 * H, 0], [0.36 * H, -0.03 * H, 0], [tip, -0.1 * H, 0]],
    [0.42 * H, 0.45 * H, 0.3 * H, 0.17 * H], [0.37 * H, 0.38 * H, 0.25 * H, 0.15 * H], { cap: [0.9, 0.7], radial: 18 }));
  put(head, ell(H * 0.1, H * 0.09, H * 0.13), tip + H * 0.02, -H * 0.08);
  const jaw = pivot(head, H * 0.12, -H * 0.24, 0);
  jaw.add(loft([[0, 0, 0], [0.25 * H + S * 0.45, -0.02 * H, 0], [0.2 * H + S * 0.75, 0.01 * H, 0]], [0.12 * H, 0.09 * H, 0.05 * H], [0.22 * H, 0.17 * H, 0.09 * H], { radial: 12, cap: [0.6, 0.8] }));
  for (const sz of SIDES) put(head, ell(H * 0.075, H * 0.075, H * 0.055, 16), H * 0.28, H * 0.13, sz * H * 0.34);
  const ears: T.Group[] = [];
  for (const sz of SIDES) {
    const e = pivot(head, -H * 0.14, H * 0.32, sz * H * 0.27);
    if (q.bigEars) {
      e.position.set(-H * 0.12, H * 0.12, sz * H * 0.34);
      put(e, loft([[0, 0.25 * q.ear, 0], [-0.25 * q.ear, -0.2 * q.ear, 0], [-0.05 * q.ear, -0.8 * q.ear, 0]], [0.45 * q.ear, 0.62 * q.ear, 0.25 * q.ear], [0.05 * q.ear, 0.05 * q.ear, 0.04 * q.ear], { ref: [1, 0, 0], radial: 14, cap: [0.9, 0.9] }), 0, 0, sz * q.ear * 0.06);
    } else {
      e.add(loft([[0, 0, 0], [0, 0.5 * q.ear, 0], [0, q.ear, 0]], [0.2 * q.ear, 0.27 * q.ear, 0.02 * q.ear], [0.07 * q.ear, 0.06 * q.ear, 0.01 * q.ear], { ref: [1, 0, 0], radial: 10, cap: [0.6, 0], ringEvery: 2 }));
      e.rotation.set(sz * 0.85, 0, -0.35);
    }
    ears.push(e);
  }
  const mouth = put(head, new T.Object3D(), tip + H * 0.05, -H * 0.14);

  if (q.antlers) for (const sz of SIDES) {
    const base = pivot(head, -H * 0.04, H * 0.4, sz * H * 0.17);
    base.rotation.set(sz * 0.35, 0, 0.4);
    const A = q.antlers === 'sambar' ? H * 1.55 : H * 0.55, w = H * (q.antlers === 'sambar' ? 0.055 : 0.04);
    base.add(limb([[0, 0, 0], [0.05 * A, 0.45 * A, 0], [-0.06 * A, 0.82 * A, 0], [0.04 * A, A, 0]], [w, w * 0.85, w * 0.65, w * 0.35], { radial: 8, cap: [0.3, 0.9] }));
    base.add(limb([[0.01 * A, 0.16 * A, 0], [0.22 * A, 0.3 * A, 0], [0.36 * A, 0.5 * A, 0]], [w * 0.7, w * 0.5, w * 0.25], { radial: 8, cap: [0, 0.9] }));
    if (q.antlers === 'sambar') {
      base.add(limb([[-0.03 * A, 0.88 * A, 0], [0.12 * A, 1.08 * A, 0], [0.2 * A, 1.25 * A, 0]], [w * 0.5, w * 0.4, w * 0.2], { radial: 8, cap: [0, 0.9] }));
      base.add(limb([[0.02 * A, 0.95 * A, 0], [-0.08 * A, 1.15 * A, 0], [-0.12 * A, 1.3 * A, 0]], [w * 0.5, w * 0.4, w * 0.2], { radial: 8, cap: [0, 0.9] }));
    }
  }
  if (q.horns) for (const sz of SIDES) {
    const b = pivot(head, -H * 0.06, H * 0.36, sz * H * 0.2);
    if (q.horns === 'gaur') b.add(limb([[0, 0, 0], [0, 0.06 * H, sz * 0.3 * H], [0.02 * H, 0.3 * H, sz * 0.46 * H], [0.08 * H, 0.52 * H, sz * 0.34 * H]], [0.09 * H, 0.08 * H, 0.055 * H, 0.015 * H], { ref: [1, 0, 0], radial: 10, cap: [0.4, 0.9] }));
    else b.add(limb([[0, 0, 0], [-0.08 * H, 0.28 * H, 0], [-0.32 * H, 0.45 * H, sz * 0.04 * H], [-0.55 * H, 0.38 * H, sz * 0.06 * H]], [0.075 * H, 0.065 * H, 0.04 * H, 0.012 * H], { ref: [0, 0, 1], radial: 10, cap: [0.4, 0.9] }));
  }
  const trunk: T.Group[] = [];
  if (q.trunk) {
    let at: T.Object3D = pivot(head, tip - H * 0.05, -H * 0.12, 0);
    const n = 9, seg = H * 0.16;
    for (let i = 0; i < n; i++) {
      const j = pivot(at, 0, i ? -seg : 0, 0);
      const r0 = H * (0.16 - i * 0.012), r1 = H * (0.16 - (i + 1) * 0.012);
      j.add(loft([[0, 0.02 * H, 0], [0, -seg * 1.06, 0]], [r0, r1], [r0 * 0.95, r1 * 0.95], { ref: [1, 0, 0], radial: 14, cap: [0.5, 0.5], ringEvery: 2 }));
      trunk.push(j); at = j;
    }
    put(at, new T.Object3D(), 0, -seg).add(mouth);
    mouth.position.set(0, 0, 0);
  }
  if (q.tusks) for (const sz of SIDES) {
    if (q.tusks === 'elephant') put(head, limb([[0, 0, 0], [0.2 * H, -0.32 * H, sz * 0.03 * H], [0.45 * H, -0.42 * H, sz * 0.06 * H], [0.66 * H, -0.28 * H, sz * 0.08 * H]], [0.07 * H, 0.06 * H, 0.04 * H, 0.01 * H], { ref: [0, 0, 1], cap: [0.3, 0.9] }), H * 0.42, -H * 0.2, sz * H * 0.17);
    else put(head, limb([[0, 0, 0], [0.06 * H, 0.08 * H, sz * 0.03 * H], [0.04 * H, 0.18 * H, sz * 0.06 * H]], [0.03 * H, 0.025 * H, 0.008 * H], { ref: [0, 0, 1], radial: 8, cap: [0.3, 0.9] }), tip - H * 0.12, -H * 0.16, sz * H * 0.13);
  }

  const tailBase = pivot(body, -0.47 * L, 0.2 * Hh, 0);
  if (q.bushy) {
    // a plume that rises over the back
    const t = q.tail;
    tailBase.add(loft([[0, 0, 0], [-0.25 * t, 0.2 * t, 0], [-0.3 * t, 0.6 * t, 0], [-0.12 * t, 0.92 * t, 0], [0.08 * t, 0.98 * t, 0]],
      [q.tailR * 1.4, q.tailR * 2.4, q.tailR * 2.8, q.tailR * 2.4, q.tailR * 1.3], [q.tailR * 1.2, q.tailR * 2.0, q.tailR * 2.3, q.tailR * 2.0, q.tailR * 1.1], { ref: [0, 0, 1], radial: 16, cap: [0.6, 0.9] }));
  } else {
    const pts: V[] = [[0, 0, 0]];
    let x = 0, y = 0;
    for (let k = 1; k <= 5; k++) { const a = q.tailHang + (q.tailCurl ?? 0) * (k / 5); x -= Math.cos(a) * q.tail / 5; y -= Math.sin(a) * q.tail / 5; pts.push([x, y, 0]); }
    tailBase.add(loft(pts, [q.tailR * 1.7, q.tailR * 1.2, q.tailR, q.tailR * 0.85, q.tailR * 0.75, q.tailR * 0.9], undefined, { ref: [0, 0, 1], radial: 10, cap: [0.6, 0.9], ringEvery: 2 }));
  }

  return {
    root, mouth,
    update(t, lv) {
      body.position.y = baseY + Math.sin(t * 1.7) * Hh * 0.008;
      torso.scale.set(torsoBase.x, torsoBase.y * (1 + Math.sin(t * 1.7) * 0.012 + lv * 0.04), torsoBase.z * (1 + Math.sin(t * 1.7) * 0.01 + lv * 0.05));
      neck.rotation.z = -q.neckAngle + lv * (q.callHead ?? 0.45) + Math.sin(t * 0.5) * 0.04;
      head.rotation.y = Math.sin(t * 0.37) * 0.4 * (1 - lv);
      head.rotation.z = headZ + lv * 0.3;
      jaw.rotation.z = -(0.02 + lv * 0.5);
      ears.forEach((e, i) => { if (q.bigEars) e.rotation.y = (i ? -1 : 1) * (0.12 + Math.sin(t * 1.2) * 0.12 + lv * 0.45); else e.rotation.y = Math.max(0, Math.sin(t * 0.9 + i * 2)) ** 12 * 0.6; });
      tailBase.rotation.y = Math.sin(t * 1.8) * (q.bushy ? 0.06 : 0.18);
      tailBase.rotation.z = q.bushy ? Math.sin(t * 1.1) * 0.05 : 0;
      trunk.forEach((j, i) => { j.rotation.z = 0.05 + Math.sin(t * 0.8 + i * 0.5) * 0.05 + lv * 0.42 * (i / 8 + 0.4); });
      legs.forEach((l, i) => { l.rotation.z = Math.sin(t * 0.6 + i) * 0.015; });
    },
  };
}

// ---------------------------------------------------------------- frogs and toads
function frog(kind: 'frog' | 'toad' | 'bullfrog'): Rig {
  const toad = kind === 'toad', bull = kind === 'bullfrog';
  // frog: slender, pointed snout, long legs, ridges down the back. toad: round, blunt, warty, short legs, glands
  // behind the eyes. bullfrog: a very broad flat head with big eardrums and a sac on each side.
  const W = toad ? 1.12 : bull ? 1.1 : 0.92, legK = toad ? 0.78 : bull ? 1.05 : 1.22, snout = toad ? 0.9 : bull ? 0.98 : 1.02;
  const root = new T.Group();
  const body = pivot(root, 0, toad ? 0.5 : 0.44, 0);
  body.rotation.z = toad ? 0.22 : 0.26;
  const torso = put(body, loft([[-0.78, 0.02, 0], [-0.45, 0.09, 0], [0.05, 0.07, 0], [0.48, 0.02, 0], [0.8, -0.03, 0], [snout, -0.07, 0]],
    toad ? [0.2, 0.42, 0.44, 0.3, 0.2, 0.1] : [0.17, 0.34, 0.31, 0.22, 0.15, 0.08],
    [0.28 * W, 0.5 * W, 0.56 * W, (bull ? 0.64 : 0.54) * W, (bull ? 0.52 : 0.42) * W, (bull ? 0.3 : 0.22) * W], { cap: [0.8, 0.9], radial: 22 }));
  const torsoBase = torso.scale.clone();
  const eyes: T.Group[] = [];
  const er = toad ? 0.15 : bull ? 0.17 : 0.18, ex = toad ? 0.56 : 0.6, ey = toad ? 0.36 : 0.3;
  for (const sz of SIDES) {
    const e = pivot(body, ex, ey, sz * 0.29 * W);
    put(e, ell(er, er * 0.9, er, 20));
    e.add(strokes([[[er * 0.2, er * 0.95, sz * er * 0.2], [er * 0.95, er * 0.3, sz * er * 0.3], [er * 0.75, -er * 0.4, sz * er * 0.6]],
      Array.from({ length: 13 }, (_, k): V => { const u = (k / 12) * Math.PI * 2; return [er * 0.25 + Math.cos(u) * er * 0.38, er * 0.12 + Math.sin(u) * er * 0.22, sz * er * 0.93]; })], 2));   // lid line, pupil
    eyes.push(e);
    if (toad) put(body, ell(0.24, 0.1, 0.11, 12), 0.32, 0.36, sz * 0.34 * W).rotation.y = sz * 0.5;   // parotoid glands
    else put(body, ell(0.025, bull ? 0.13 : 0.075, bull ? 0.13 : 0.075, 16), 0.4, 0.1, sz * (bull ? 0.6 : 0.47) * W);   // eardrum
  }
  const marks: V[][] = [];
  for (const sz of SIDES) marks.push([[snout - 0.02, -0.08, sz * 0.05], [0.8, -0.1, sz * (bull ? 0.46 : 0.36) * W], [0.42, -0.1, sz * (bull ? 0.62 : 0.5) * W]]);   // the mouth line
  if (kind === 'frog') for (const sz of SIDES) marks.push([[0.5, 0.25, sz * 0.32 * W], [0.05, 0.4, sz * 0.38 * W], [-0.45, 0.41, sz * 0.32 * W], [-0.7, 0.2, sz * 0.2 * W]]);   // back ridges
  body.add(strokes(marks));
  if (toad) for (let i = 0; i < 40; i++) {
    const x = -0.6 + ((i * 0.618) % 1) * 1.15, a = -1.25 + ((i * 0.382) % 1) * 2.5;
    const k = Math.sqrt(Math.max(0.15, 1 - ((x + 0.05) / 0.9) ** 2));
    put(body, ell(0.05, 0.035, 0.05, 6), x, 0.06 + Math.cos(a) * 0.42 * k, Math.sin(a) * 0.55 * W * k);   // warts
  }
  // arms and the folded hind legs, with webbed feet and spread toes
  const toes: V[][] = [];
  for (const sz of SIDES) {
    root.add(limb([[0.5, 0.36, sz * 0.32 * W], [0.62, 0.2, sz * 0.46 * W], [0.72, 0.05, sz * 0.5 * W]], [0.1, 0.075, 0.06], { cap: [0.6, 0.6] }));
    for (const d of [-0.55, -0.15, 0.25, 0.65]) toes.push([[0.72, 0.03, sz * 0.5 * W], [0.72 + Math.cos(d) * 0.17, 0.015, sz * (0.5 * W + Math.sin(d + 0.4) * 0.15)]]);
    const hip: V = [-0.55, 0.34, sz * 0.32 * W], knee: V = [-0.02, 0.32, sz * 0.82 * W], ankle: V = [-0.62 * legK, 0.13, sz * 0.88 * W], heel: V = [-0.22 * legK, 0.05, sz * 0.96 * W];
    root.add(limb([hip, knee, ankle, heel], [toad ? 0.16 : 0.18, 0.11, 0.075, 0.05], { ref: [0, 1, 0], cap: [0.6, 0.6], radial: 14 }));
    for (const d of [-0.6, -0.3, 0, 0.3, 0.6]) toes.push([heel, [heel[0] + Math.cos(d) * 0.45 * legK, 0.015, heel[2] + sz * Math.sin(d + 0.3) * 0.32]]);
    const web = put(root, ell(0.24 * legK, 0.012, 0.15), heel[0] + 0.2 * legK, 0.02, heel[2] + sz * 0.06);
    web.rotation.y = -sz * 0.3;
  }
  root.add(strokes(toes, 1));
  const sacs: T.Mesh[] = [];
  if (bull) for (const sz of SIDES) sacs.push(put(body, ell(0.24, 0.22, 0.22, 20), 0.55, -0.08, sz * 0.62 * W));
  else sacs.push(put(body, ell(0.32, 0.26, 0.34, 20), 0.7, -0.2, 0));
  const sacBase = sacs[0]!.scale.clone();
  const mouth = put(body, new T.Object3D(), snout - 0.15, -0.12);
  return {
    root, mouth,
    update(t, lv) {
      const k = 0.2 + lv * 0.95 + (1 - lv) * Math.sin(t * 9) * 0.03;
      sacs.forEach((s) => s.scale.set(sacBase.x * k, sacBase.y * k, sacBase.z * k));
      torso.scale.set(torsoBase.x, torsoBase.y * (1 - lv * 0.1 + Math.sin(t * 1.4) * 0.015), torsoBase.z * (1 - lv * 0.04));
      const blink = Math.sin(t * 0.8) > 0.996 ? 0.15 : 1;
      eyes.forEach((e) => { e.scale.y = blink; });
    },
  };
}

// ---------------------------------------------------------------- insects
function insect(kind: 'cricket' | 'katydid' | 'cicada'): Rig {
  const root = new T.Group();
  const cic = kind === 'cicada', katy = kind === 'katydid';
  // head, thorax and abdomen as one smooth body
  const abdomen = put(root, loft(cic
    ? [[-0.85, 0.36, 0], [-0.4, 0.4, 0], [0.25, 0.45, 0], [0.7, 0.47, 0], [1.02, 0.44, 0]]
    : [[-0.98, 0.34, 0], [-0.4, 0.38, 0], [0.3, 0.42, 0], [0.72, 0.45, 0], [1.05, 0.44, 0]],
  cic ? [0.12, 0.26, 0.3, 0.27, 0.2] : [0.08, 0.2, 0.2, 0.2, 0.19],
  cic ? [0.14, 0.32, 0.38, 0.4, 0.34] : [0.09, 0.24, 0.24, 0.22, 0.2], { cap: [0.8, 0.9], radial: 18 }));
  const abBase = abdomen.scale.clone();
  for (const sz of SIDES) put(root, ell(cic ? 0.12 : 0.085, cic ? 0.11 : 0.09, cic ? 0.1 : 0.085, 16), cic ? 0.98 : 1.02, 0.5, sz * (cic ? 0.4 : 0.16));
  if (!cic) root.add(strokes([[[0.55, 0.63, -0.18], [0.72, 0.68, 0], [0.55, 0.63, 0.18]], [[0.45, 0.6, -0.2], [0.45, 0.66, 0], [0.45, 0.6, 0.2]]]));   // the saddle over the thorax
  // segment rings on the abdomen
  const rings: V[][] = [];
  for (let i = 0; i < 6; i++) { const x = -0.7 + i * 0.16; rings.push(Array.from({ length: 9 }, (_, k) => { const a = -1.4 + k * 0.35; return [x, 0.38 + Math.cos(a) * (cic ? 0.27 : 0.2), Math.sin(a) * (cic ? 0.33 : 0.23)] as V; })); }
  root.add(strokes(rings, 3));
  const antennae: T.Group[] = [];
  if (!cic) for (const sz of SIDES) {
    const a = pivot(root, 1.12, 0.56, sz * 0.07);
    const L = katy ? 1.7 : 1.15;
    a.add(strokes([[[0, 0, 0], [0.3 * L, 0.35, sz * 0.2], [-0.1 * L, 0.75, sz * 0.55 * L], [-0.9 * L, 0.72, sz * 0.9 * L], [-1.6 * L, 0.4, sz * 1.1 * L]]], 10));
    antennae.push(a);
  }
  // wings: thin leaf shapes held over the back, with glowing veins
  const wings: T.Group[] = [];
  for (const sz of SIDES) {
    const w = pivot(root, 0.55, cic ? 0.62 : 0.58, sz * 0.03);
    const len = cic ? 1.75 : katy ? 1.65 : 1.15, wide = cic ? 0.34 : katy ? 0.3 : 0.18;
    w.add(loft([[0, 0, sz * 0.08], [-0.3 * len, 0, sz * (0.08 + wide * 0.7)], [-0.75 * len, 0, sz * (0.06 + wide * 0.6)], [-len, 0, sz * 0.04]],
      [0.012, 0.01, 0.01, 0.006], [0.05, wide, wide * 0.85, 0.04], { ref: [0, 1, 0], radial: 10, cap: [0.6, 0.9], ringEvery: 4, longEvery: 5 }));
    w.add(strokes([0.25, 0.5, 0.75, 0.95].map((k): V[] => [[0, 0.012, sz * 0.08], [-0.4 * len, 0.012, sz * (0.08 + wide * k * 0.8)], [-0.95 * len, 0.01, sz * (0.05 + wide * k * 0.6)]])));
    if (cic) w.add(strokes([0.3, 0.55, 0.8].map((k): V[] => [[-k * len, 0.012, sz * (0.08 + wide * 0.15)], [-k * len - 0.08, 0.012, sz * (0.06 + wide * 0.75)]]), 1));   // cross veins
    w.rotation.x = sz * (kind === 'cricket' ? 0.08 : cic ? 0.85 : 0.55);
    wings.push(w);
  }
  // legs: two thin pairs in front, a strong jumping pair behind
  const legs: T.Group[] = [];
  for (const sz of SIDES) {
    for (const x of [0.85, 0.58]) {
      const l = pivot(root, x, 0.34, sz * 0.14);
      l.add(limb([[0, 0, 0], [0.12, -0.08, sz * 0.25], [x > 0.7 ? 0.28 : -0.05, -0.34, sz * 0.36]], [0.035, 0.03, 0.022], { radial: 8, cap: [0.5, 0.5] }));
      legs.push(l);
    }
    if (cic) { const l = pivot(root, 0.2, 0.32, sz * 0.18); l.add(limb([[0, 0, 0], [-0.1, -0.1, sz * 0.25], [-0.3, -0.32, sz * 0.36]], [0.04, 0.035, 0.025], { radial: 8, cap: [0.5, 0.5] })); legs.push(l); continue; }
    const knee: V = [-0.5, 0.66, sz * 0.3];
    root.add(limb([[0.32, 0.36, sz * 0.2], [-0.1, 0.6, sz * 0.27], knee], [0.08, 0.1, 0.045], { radial: 12, cap: [0.6, 0.6] }));
    root.add(limb([knee, [-0.72, 0.34, sz * 0.36], [-0.92, 0.02, sz * 0.4]], [0.035, 0.028, 0.02], { radial: 8, cap: [0.5, 0.5] }));
  }
  if (!cic) root.add(strokes(SIDES.map((sz): V[] => [[-0.95, 0.36, sz * 0.05], [-1.15, 0.42, sz * 0.12], [-1.3, 0.46, sz * 0.15]])));
  const mouth = put(root, new T.Object3D(), cic ? -0.3 : 0.1, 0.8);
  return {
    root, mouth,
    update(t, lv, hi) {
      const drive = Math.max(lv, hi);
      wings.forEach((w, i) => {
        const sz = i ? -1 : 1;
        if (kind === 'cricket') { w.rotation.z = -(0.03 + Math.min(1, drive * 1.6) * 0.55); w.rotation.y = sz * (0.04 + Math.sin(t * 140) * 0.09 * drive); }
        else if (katy) w.rotation.x = sz * (0.55 + Math.sin(t * 120) * 0.08 * drive);
        else w.rotation.x = sz * (0.85 + drive * 0.06);
      });
      if (cic) abdomen.scale.set(abBase.x, abBase.y * (1 + Math.sin(t * 110) * 0.05 * drive), abBase.z * (1 + Math.sin(t * 110) * 0.06 * drive));
      antennae.forEach((a, i) => { a.rotation.y = Math.sin(t * 1.3 + i * 1.7) * 0.12; a.rotation.z = Math.sin(t * 0.9 + i) * 0.06; });
      legs.forEach((l, i) => { l.rotation.y = Math.sin(t * 0.7 + i) * 0.03; });
    },
  };
}

// ---------------------------------------------------------------- lizards
interface Li { len: number; tail: number; dewlap?: boolean; crest?: boolean; tongue?: boolean; bob?: boolean; heavy?: boolean }
function lizard(l: Li): Rig {
  const root = new T.Group();
  const k = l.heavy ? 1.2 : 1;
  const body = pivot(root, 0, 0.26 * k, 0);
  // neck to hips as one body; the tail sweeps away from the hips in a gentle S
  body.add(loft([[0.62 * l.len, 0.03, 0], [0.3 * l.len, 0.02, 0], [-0.3 * l.len, 0.0, 0], [-0.62 * l.len, -0.02, 0]],
    [0.12 * k, 0.17 * k, 0.17 * k, 0.12 * k], [0.15 * k, 0.26 * k, 0.26 * k, 0.17 * k], { cap: [0.4, 0.4], radial: 18 }));
  const tail = pivot(body, -0.58 * l.len, -0.02, 0);
  tail.add(loft([[0, 0, 0], [-0.32 * l.tail, -0.06, 0.1 * l.tail], [-0.5 * l.tail, -0.1, 0.38 * l.tail], [-0.36 * l.tail, -0.12, 0.62 * l.tail], [-0.05 * l.tail, -0.13, 0.66 * l.tail]],
    [0.11 * k, 0.08 * k, 0.055 * k, 0.03 * k, 0.01], [0.15 * k, 0.1 * k, 0.06 * k, 0.03 * k, 0.01], { cap: [0.3, 0.6], radial: 14 }));
  if (l.crest) body.add(strokes([Array.from({ length: 12 }, (_, i): V => [0.62 * l.len - i * 0.1, 0.18 * k + (i % 2) * 0.08, 0])], 1));
  const head = pivot(body, 0.62 * l.len, 0.04, 0);
  head.add(loft([[-0.05, 0.02, 0], [0.2, 0.04, 0], [0.4, 0.0, 0], [0.55, -0.03, 0]], [0.12 * k, 0.12 * k, 0.08 * k, 0.04], [0.15 * k, 0.15 * k, 0.1 * k, 0.04], { cap: [0.5, 0.7], radial: 16 }));
  for (const sz of SIDES) put(head, ell(0.04, 0.04, 0.03, 14), 0.3, 0.08, sz * 0.12 * k);
  head.add(strokes(SIDES.map((sz): V[] => [[0.55, -0.04, sz * 0.02], [0.4, -0.05, sz * 0.1 * k], [0.18, -0.04, sz * 0.15 * k]])));
  if (l.dewlap) put(head, loft([[0.25, -0.08, 0], [0.12, -0.2, 0], [-0.02, -0.08, 0]], [0.03, 0.08, 0.03], [0.015, 0.015, 0.015], { ref: [1, 0, 0], radial: 10 }));
  let tongue: T.Group | null = null;
  if (l.tongue) { tongue = pivot(head, 0.55, -0.03, 0); tongue.add(strokes([[[0, 0, 0], [0.2, 0, 0], [0.3, 0, 0.04]], [[0.2, 0, 0], [0.3, 0, -0.04]]], 1)); }
  const toes: V[][] = [];
  for (const x of [0.45 * l.len, -0.45 * l.len]) for (const sz of SIDES) {
    const front = x > 0, sx = front ? 1 : -1;
    const hip: V = [x, 0.22 * k, sz * 0.18 * k], knee: V = [x + sx * 0.05, 0.28 * k, sz * 0.42 * k], foot: V = [x + sx * 0.14, 0.02, sz * 0.5 * k];
    root.add(limb([hip, knee, foot], [0.07 * k, 0.055 * k, 0.04 * k], { ref: [0, 1, 0], radial: 10 }));
    for (const d of [-0.6, -0.2, 0.2, 0.6, 1.0]) toes.push([foot, [foot[0] + Math.cos(d) * 0.14 * sx, 0.01, foot[2] + sz * Math.sin(d) * 0.12]]);
  }
  root.add(strokes(toes, 1));
  const mouth = put(head, new T.Object3D(), 0.55, 0);
  return {
    root, mouth,
    update(t) {
      const bob = l.bob ? Math.max(0, Math.sin(t * 2.4)) ** 6 * (Math.sin(t * 0.35) > 0.2 ? 1 : 0) : 0;
      head.rotation.z = -0.05 + bob * 0.35;
      body.position.y = 0.26 * k + bob * 0.04;
      head.rotation.y = Math.sin(t * 0.3) * 0.25;
      tail.rotation.y = Math.sin(t * 1.1) * 0.12;
      if (tongue) tongue.scale.x = Math.max(0, Math.sin(t * 3)) ** 3 * (Math.sin(t * 0.45) > 0 ? 1 : 0) + 0.001;
    },
  };
}

// ---------------------------------------------------------------- snakes
function snake(hood: boolean): Rig {
  const root = new T.Group();
  // a coil that thickens from the tail tip to the neck
  const pts: V[] = [];
  for (let i = 0; i <= 32; i++) { const a = i * 0.36, r = 0.4 + i * 0.027; pts.push([Math.cos(a) * r, 0.12 + (i < 6 ? (6 - i) * 0.03 : 0), Math.sin(a) * r]); }
  root.add(loft(pts, [0.02, 0.06, 0.1, 0.12, 0.13, 0.13], [0.02, 0.07, 0.12, 0.14, 0.15, 0.15], { cap: [0.4, 0.4], radial: 14, ringEvery: 4, density: 22 }));
  const end = pts[pts.length - 1]!;
  const neck: T.Group[] = [];
  let at: T.Object3D = pivot(root, end[0], 0.12, end[2]);
  const n = hood ? 7 : 6;
  for (let i = 0; i < n; i++) {
    const j = pivot(at, 0, i ? 0.17 : 0, 0);
    j.rotation.z = i === 0 ? -0.15 : 0.04;
    j.add(loft([[0, -0.02, 0], [0, 0.19, 0]], [0.12, 0.115], [0.13, 0.125], { ref: [1, 0, 0], radial: 14, cap: [0.4, 0.4], ringEvery: 2 }));
    neck.push(j); at = j;
  }
  const head = pivot(at, 0, 0.17, 0); head.rotation.z = -Math.PI / 2 + 0.2;
  head.add(loft([[-0.06, 0, 0], [0.12, 0.01, 0], [0.3, 0, 0], [0.38, -0.01, 0]], [0.1, 0.1, 0.07, 0.04], [0.12, 0.15, 0.1, 0.05], { cap: [0.5, 0.7], radial: 16 }));
  for (const sz of SIDES) put(head, ell(0.03, 0.03, 0.025, 14), 0.22, 0.06, sz * 0.1);
  if (hood) {
    const h = pivot(neck[n - 3]!, 0, 0, 0);
    h.add(loft([[-0.03, -0.05, 0], [-0.03, 0.2, 0], [-0.03, 0.44, 0]], [0.04, 0.05, 0.04], [0.14, 0.36, 0.16], { ref: [1, 0, 0], radial: 16, cap: [0.9, 0.9] }));
    // the spectacle mark on the back of the hood
    h.add(strokes(SIDES.map((sz): V[] => Array.from({ length: 9 }, (_, k): V => { const u = (k / 8) * Math.PI * 2; return [-0.08, 0.27 + Math.sin(u) * 0.06, sz * (0.09 + Math.cos(u) * 0.06)]; })), 3));
  }
  const tongue = pivot(head, 0.38, -0.02, 0);
  tongue.add(strokes([[[0, 0, 0], [0.16, 0, 0], [0.24, 0, 0.035]], [[0.16, 0, 0], [0.24, 0, -0.035]]], 1));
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
function primate(p: { tail: number; ruff?: boolean; crest?: boolean }): Rig {
  const root = new T.Group();
  // pelvis to shoulders, leaning forward a little
  const torso = put(root, loft([[-0.12, 0.2, 0], [-0.05, 0.55, 0], [0.06, 0.9, 0], [0.12, 1.08, 0]], [0.3, 0.3, 0.3, 0.22], [0.3, 0.27, 0.32, 0.26], { ref: [1, 0, 0], radial: 18, cap: [0.6, 0.5] }));
  const torsoBase = torso.scale.clone();
  const neck = pivot(root, 0.14, 1.12, 0);
  const head = pivot(neck, 0.04, 0.16, 0);
  head.add(loft([[-0.22, 0.02, 0], [0, 0.04, 0], [0.18, 0.0, 0]], [0.24, 0.27, 0.2], [0.23, 0.25, 0.2], { cap: [0.9, 0.6], radial: 18 }));
  head.add(loft([[0.12, -0.06, 0], [0.24, -0.1, 0], [0.32, -0.12, 0]], [0.12, 0.1, 0.07], [0.12, 0.1, 0.07], { cap: [0.4, 0.8], radial: 14 }));
  head.add(strokes([[[0.2, 0.12, -0.17], [0.25, 0.14, 0], [0.2, 0.12, 0.17]]]));   // brow ridge
  if (p.ruff) put(head, ell(0.3, 0.3, 0.31, 20), -0.06, 0.02);
  if (p.crest) head.add(strokes(Array.from({ length: 7 }, (_, i): V[] => [[-0.1 + i * 0.03, 0.25, (i - 3) * 0.03], [-0.12 + i * 0.03, 0.36, (i - 3) * 0.035]]), 1));
  for (const sz of SIDES) { put(head, ell(0.035, 0.035, 0.03, 14), 0.2, 0.05, sz * 0.075); put(head, ell(0.025, 0.07, 0.06, 14), -0.02, 0.04, sz * 0.25); }
  const jaw = pivot(head, 0.16, -0.14, 0);
  jaw.add(loft([[0, 0, 0], [0.12, -0.01, 0]], [0.04, 0.03], [0.09, 0.06], { cap: [0.6, 0.8], radial: 12 }));
  const arms: T.Group[] = [];
  const fingers: V[][] = [];
  for (const sz of SIDES) {
    const sh = pivot(root, 0.14, 1.0, sz * 0.27);
    sh.add(limb([[0, 0.05, 0], [0.08, -0.38, sz * 0.06], [0.42, -0.62, sz * 0.03], [0.5, -0.78, 0]], [0.1, 0.075, 0.06, 0.05], { radial: 12 }));
    arms.push(sh);
    // thigh forward to a raised knee, shin down to the foot
    root.add(limb([[-0.05, 0.24, sz * 0.18], [0.35, 0.42, sz * 0.26], [0.5, 0.2, sz * 0.27], [0.55, 0.04, sz * 0.26]], [0.16, 0.11, 0.08, 0.06], { radial: 14 }));
    put(root, ell(0.17, 0.04, 0.08), 0.66, 0.035, sz * 0.27);
    for (const d of [-0.3, -0.1, 0.1, 0.3]) fingers.push([[0.76, 0.03, sz * 0.27 + d * 0.15], [0.86, 0.02, sz * 0.27 + d * 0.2]]);
  }
  root.add(strokes(fingers, 1));
  const tailG = pivot(root, -0.3, 0.22, 0);
  const L = p.tail;
  tailG.add(loft([[0, 0, 0], [-0.4 * L, -0.18, 0.1], [-0.8 * L, -0.2, 0.35 * L], [-0.9 * L, -0.18, 0.75 * L], [-0.6 * L, -0.15, 1.0 * L]], [0.06, 0.05, 0.045, 0.04, 0.03], undefined, { radial: 10, ringEvery: 3 }));
  const mouth = put(head, new T.Object3D(), 0.34, -0.12);
  return {
    root, mouth,
    update(t, lv) {
      neck.rotation.z = lv * 0.45 + Math.sin(t * 0.5) * 0.03;
      head.rotation.y = Math.sin(t * 0.33) * 0.5 * (1 - lv);
      jaw.rotation.z = -(0.02 + lv * 0.6);
      torso.scale.set(torsoBase.x * (1 + lv * 0.04), torsoBase.y * (1 + Math.sin(t * 1.6) * 0.012), torsoBase.z * (1 + lv * 0.05));
      arms.forEach((a, i) => { a.rotation.z = Math.sin(t * 0.8 + i) * 0.02; });
      tailG.rotation.y = Math.sin(t * 0.6) * 0.15;
    },
  };
}

// ---------------------------------------------------------------- catalogue
export function build(plan: Plan): Rig {
  switch (plan) {
    case 'frog': case 'toad': case 'bullfrog': return frog(plan);
    case 'cricket': case 'katydid': case 'cicada': return insect(plan);
    case 'deer': return quadruped({ len: 1.9, h: 0.85, girth: 0.72, leg: 1.05, legR: 0.07, neck: 0.75, neckR: 0.15, neckAngle: 0.45, head: 0.42, snout: 0.38, ear: 0.32, tail: 0.28, tailR: 0.06, tailHang: 1.1, antlers: 'sambar' });
    case 'muntjac': return quadruped({ len: 1.25, h: 0.6, girth: 0.5, leg: 0.7, legR: 0.05, neck: 0.45, neckR: 0.1, neckAngle: 0.6, head: 0.32, snout: 0.26, ear: 0.22, tail: 0.22, tailR: 0.05, tailHang: 0.8, antlers: 'muntjac' });
    case 'gaur': return quadruped({ len: 2.4, h: 1.25, girth: 1.0, leg: 0.95, legR: 0.11, neck: 0.35, neckR: 0.32, neckAngle: 1.05, head: 0.55, snout: 0.35, ear: 0.26, tail: 0.75, tailR: 0.05, tailHang: 1.35, horns: 'gaur', hump: 1.2, callHead: 0.25 });
    case 'tahr': return quadruped({ len: 1.5, h: 0.8, girth: 0.68, leg: 0.75, legR: 0.07, neck: 0.4, neckR: 0.17, neckAngle: 0.7, head: 0.38, snout: 0.26, ear: 0.18, tail: 0.18, tailR: 0.05, tailHang: 0.9, horns: 'tahr' });
    case 'boar': return quadruped({ len: 1.6, h: 0.85, girth: 0.72, leg: 0.48, legR: 0.07, neck: 0.15, neckR: 0.3, neckAngle: 1.25, head: 0.5, snout: 0.5, ear: 0.2, tail: 0.3, tailR: 0.03, tailHang: 1.3, tusks: 'boar', hump: 0.6, callHead: 0.2 });
    case 'elephant': return quadruped({ len: 2.7, h: 1.55, girth: 1.4, leg: 1.2, legR: 0.22, neck: 0.1, neckR: 0.55, neckAngle: 1.2, head: 0.95, snout: 0.2, ear: 0.95, tail: 0.8, tailR: 0.05, tailHang: 1.4, feet: 'pillar', trunk: true, tusks: 'elephant', bigEars: true, callHead: 0.35 });
    case 'tiger': return quadruped({ len: 2.1, h: 0.75, girth: 0.68, leg: 0.68, legR: 0.1, neck: 0.3, neckR: 0.23, neckAngle: 0.95, head: 0.48, snout: 0.22, ear: 0.14, tail: 1.1, tailR: 0.06, tailHang: 1.0, tailCurl: -1.1, feet: 'paw', stripes: true, callHead: 0.35 });
    case 'civet': return quadruped({ len: 1.3, h: 0.42, girth: 0.4, leg: 0.32, legR: 0.05, neck: 0.25, neckR: 0.11, neckAngle: 0.95, head: 0.3, snout: 0.3, ear: 0.13, tail: 1.0, tailR: 0.06, tailHang: 0.45, tailCurl: 0.25, feet: 'paw', spots: true });
    case 'canid': return quadruped({ len: 1.4, h: 0.6, girth: 0.5, leg: 0.6, legR: 0.06, neck: 0.35, neckR: 0.14, neckAngle: 0.8, head: 0.36, snout: 0.34, ear: 0.24, tail: 0.6, tailR: 0.09, tailHang: 0.95, tailCurl: 0.2, feet: 'paw', callHead: 0.5 });
    case 'squirrel': return quadruped({ len: 0.9, h: 0.42, girth: 0.38, leg: 0.22, legR: 0.045, neck: 0.12, neckR: 0.11, neckAngle: 0.9, head: 0.3, snout: 0.14, ear: 0.11, tail: 1.0, tailR: 0.1, tailHang: 0, feet: 'paw', bushy: true, backStripes: true, callHead: 0.3 });
    case 'giant_squirrel': return quadruped({ len: 1.1, h: 0.48, girth: 0.44, leg: 0.26, legR: 0.055, neck: 0.12, neckR: 0.13, neckAngle: 0.9, head: 0.34, snout: 0.15, ear: 0.13, tail: 1.3, tailR: 0.12, tailHang: 0, feet: 'paw', bushy: true, callHead: 0.3 });
    case 'macaque': return primate({ tail: 1.0 });
    case 'langur': return primate({ tail: 1.4, ruff: true, crest: true });
    case 'lizard': return lizard({ len: 0.9, tail: 2.0, dewlap: true, crest: true, bob: true });
    case 'monitor': return lizard({ len: 1.3, tail: 2.2, tongue: true, heavy: true });
    case 'skink': return lizard({ len: 0.85, tail: 1.3 });
    case 'snake': return snake(false);
    case 'cobra': return snake(true);
  }
}

/** Fit any rig into the same footprint so tiny crickets and big gaur fill the stage alike. */
export function fit(rig: Rig, size = 2.8) {
  const holder = new T.Group();
  holder.add(rig.root);
  rig.root.updateMatrixWorld(true);
  const box = new T.Box3().setFromObject(rig.root);
  const dim = box.getSize(new T.Vector3());
  const s = size / Math.max(dim.x, dim.y * 1.25, dim.z);
  const c = box.getCenter(new T.Vector3());
  rig.root.position.set(-c.x, -box.min.y, -c.z);
  holder.scale.setScalar(s);
  return holder;
}
