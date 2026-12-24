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

/** Points on the skin of a loft: t along it (0-1), angle a from the top, side sz. For marks that must lie on the body. */
function skin(spine: V[], ry: number[], rz: number[]) {
  const curve = new T.CatmullRomCurve3(spine.map(v3), false, 'centripetal');
  return (t: number, a: number, sz: number, lift = 1.015): V => {
    const p = curve.getPoint(t), tg = curve.getTangent(t).normalize(), h = new T.Vector3(0, 1, 0).addScaledVector(tg, -tg.y).normalize();
    const w = new T.Vector3().crossVectors(tg, h).normalize(), out = w.z * sz > 0 ? 1 : -1;
    p.addScaledVector(h, Math.cos(a) * interp(ry, t) * lift).addScaledVector(w, out * Math.sin(a) * interp(rz, t) * lift);
    return [p.x, p.y, p.z];
  };
}
const ring = (c: V, r: number, n = 12): V[] => Array.from({ length: n + 1 }, (_, k): V => [c[0] + Math.cos((k / n) * 6.2832) * r, c[1] + Math.sin((k / n) * 6.2832) * r, c[2]]);

/** An eyeball looking sideways (sz) and a little forward: only the rim of the iris and the pupil are drawn, so it reads as an eye. */
function eye(r: number, sz: number, slit = false) {
  const g = new T.Group(), ball = new T.Mesh(new T.SphereGeometry(r, 18, 12), BASE), line: number[] = [];
  const circle = (a: number, b: number, z: number) => { for (let i = 0; i < 20; i++) for (const k of [i, i + 1]) line.push(Math.cos((k / 20) * 6.2832) * a, Math.sin((k / 20) * 6.2832) * b, z); };
  circle(r * 0.72, r * 0.72, r * 0.72); circle(r * (slit ? 0.46 : 0.34), r * (slit ? 0.2 : 0.34), r * 0.96);
  ball.userData.wire = new T.BufferGeometry().setAttribute('position', new T.Float32BufferAttribute(line, 3));
  ball.userData.dots = new T.BufferGeometry().setAttribute('position', new T.Float32BufferAttribute([r * 0.2, r * 0.26, r * 0.98], 3));
  ball.rotation.y = sz > 0 ? 0.5 : Math.PI - 0.5;
  g.add(ball);
  return g;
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
type P4 = [number, number, number, number];
/** One mammal as a side view in points. Shoulder height is 1, the ground is y = 0. */
interface Beast {
  /** rump to chest: x, top line, belly line, half width */
  body: P4[];
  /** from inside the shoulders to the back of the head: x, y, half depth, half width */
  neck: P4[];
  /** in head space, back of the skull to the nose: x, y, half height, half width */
  head: P4[];
  /** how far the nose points down, in radians */
  nod: number;
  /** where the legs stand (x), how far apart (z), how thick the shin is */
  front: number; back: number; stance: number; shin: number;
  foot: 'hoof' | 'paw' | 'pillar';
  /** ear length and half width, and how far it leans out */
  ear: [number, number, number];
  /** the tail from its root, and its radius along it */
  tail: V[]; tailR: number[];
  muzzle?: 'pad' | 'disc';
  antlers?: 'sambar' | 'muntjac'; horns?: 'gaur' | 'tahr'; tusks?: 'boar' | 'elephant'; trunk?: boolean;
  coat?: 'stripes' | 'rosettes' | 'spots' | 'backlines' | 'bristles';
  callHead?: number;
}
function beast(b: Beast): Rig {
  const root = new T.Group();
  const CY = 0.7, body = pivot(root, 0, CY, 0);
  const spine = b.body.map(([x, top, low]): V => [x, (top + low) / 2 - CY, 0]), ry = b.body.map(([, top, low]) => (top - low) / 2), rz = b.body.map((q) => q[3]);
  const torso = put(body, loft(spine, ry, rz, { cap: [0.8, 0.8], radial: 22, ringEvery: b.coat === 'rosettes' || b.coat === 'stripes' ? 6 : 3 }));
  const on = skin(spine, ry, rz);

  const marks: V[][] = [];
  if (b.coat === 'stripes') for (let i = 0; i < 13; i++) for (const sz of SIDES) for (const off of [0, 0.011]) {
    const t = 0.1 + i * 0.066 + off, n = 6 + (i % 3);
    marks.push(Array.from({ length: n }, (_, k) => on(t + (k % 2 ? 0.014 : -0.006), 0.1 + k * 0.21, sz)));
  }
  if (b.coat === 'rosettes') for (let i = 0; i < 9; i++) for (let j = 0; j < 4; j++) for (const sz of SIDES) {
    const t = 0.12 + i * 0.092 + (j % 2) * 0.046, a = 0.34 + j * 0.42, r = 0.02 + ((i * 7 + j * 3) % 4) * 0.003;
    marks.push(Array.from({ length: 6 }, (_, k) => on(t + Math.cos(0.5 + k * 1.05) * r * 1.05, a + Math.sin(0.5 + k * 1.05) * r * 5.2, sz)));   // an open ring, as on a leopard
  }
  if (b.coat === 'spots') for (let i = 0; i < 9; i++) for (let j = 0; j < 3; j++) for (const sz of SIDES) {
    const t = 0.13 + i * 0.088, a = 0.4 + j * 0.36;
    marks.push([on(t, a, sz), on(t + 0.03, a, sz)]);
  }
  if (b.coat === 'backlines') for (const a of [0.02, 0.34]) for (const sz of SIDES) marks.push(Array.from({ length: 9 }, (_, k) => on(0.1 + k * 0.1, a, sz)));
  if (b.coat === 'bristles') for (let i = 0; i < 30; i++) { const t = 0.22 + i * 0.025, q = on(t, 0, 1); marks.push([q, [q[0] - 0.035, q[1] + 0.05 + (i % 3) * 0.014, (i % 2 ? 1 : -1) * 0.012]]); }
  if (marks.length) body.add(strokes(marks, 2));

  // legs stand on the ground and stay there while the body breathes; each joint is where the animal has it
  const legs: T.Group[] = [];
  const belly = (x: number) => { let i = b.body.findIndex((q) => q[0] >= x); i = Math.max(1, i); const [p, q] = [b.body[i - 1]!, b.body[i]!], k = (x - p[0]) / (q[0] - p[0] || 1); return p[2] + (q[2] - p[2]) * k; };
  for (const front of [true, false]) for (const sz of SIDES) {
    const x = front ? b.front : b.back, z = sz * b.stance, w = b.shin, E = belly(x), g = pivot(root, 0, 0, 0);
    if (b.foot === 'pillar') g.add(limb([[x, E + 0.3, z * 0.8], [x + 0.01, E * 0.9, z], [x, E * 0.45, z], [x, 0.03, z]], [w * 1.7, w * 1.35, w * 1.05, w * 1.12], { cap: [0.6, 0], radial: 16 }));
    else if (front) g.add(limb([[x - 0.02, E + 0.2, z * 0.8], [x - 0.09 * E, E + 0.01, z], [x + 0.02 * E, E * 0.53, z], [x - 0.02 * E, E * 0.15, z], [x + 0.05 * E, 0.035, z]], [w * 2.9, w * 1.95, w * 1.18, w * 0.86, w * 0.95], { cap: [0.6, 0] }));
    else g.add(limb([[x + 0.04 * E, E + 0.22, z * 0.75], [x + 0.2 * E, E * 0.98, z], [x - 0.16 * E, E * 0.56, z], [x - 0.1 * E, E * 0.15, z], [x - 0.02 * E, 0.035, z]], [w * 4.1, w * 2.7, w * 1.24, w * 0.9, w * 0.98], { cap: [0.6, 0] }));
    const fx = b.foot === 'pillar' ? x : front ? x + 0.05 * E : x - 0.02 * E;
    if (b.foot === 'hoof') g.add(limb([[fx - w * 0.1, 0.075, z], [fx + w * 0.55, 0.004, z]], [w * 0.95, w * 1.35], { cap: [0.3, 0], ringEvery: 1 }), strokes([[[fx + w * 0.7, 0.07, z], [fx + w * 1.75, 0.006, z]]], 1));
    else if (b.foot === 'paw') { put(g, ell(w * 2.1, w * 0.85, w * 1.5, 14), fx + w * 0.7, w * 0.8, z); g.add(strokes([-0.6, 0, 0.6].map((d): V[] => [[fx + w * 1.6, w * 1.35, z + d * w], [fx + w * 2.75, w * 0.5, z + d * w * 1.15]]), 1)); }
    else g.add(strokes([-0.8, -0.3, 0.3, 0.8].map((d): V[] => Array.from({ length: 5 }, (_, k): V => { const a = d + (k - 2) * 0.09; return [fx + Math.cos(a) * w * 1.16, 0.012 + (1 - ((k - 2) / 2) ** 2) * w * 0.4, z + Math.sin(a) * w * 1.16]; })), 2));   // toenails
    legs.push(g);
  }

  const [nx, ny] = b.neck[0]!, neck = pivot(body, nx, ny - CY, 0);
  neck.add(loft(b.neck.map(([x, y]): V => [x - nx, y - ny, 0]), b.neck.map((q) => q[2]), b.neck.map((q) => q[3]), { radial: 18, cap: [0.4, 0.5] }));
  const [hx, hy] = b.neck.at(-1)!, head = pivot(neck, hx - nx, hy - ny, 0);
  head.rotation.z = -b.nod;
  const hs = b.head.map(([x, y]): V => [x, y, 0]), hy_ = b.head.map((q) => q[2]), hz = b.head.map((q) => q[3]);
  head.add(loft(hs, hy_, hz, { cap: [0.9, b.muzzle === 'disc' ? 0.15 : 0.75], radial: 18, density: 46 }));
  const face = skin(hs, hy_, hz), tip = b.head.at(-1)!, len = tip[0], HR = Math.max(...hz);
  // the lower jaw hinges behind the eye and drops when the animal calls
  const jaw = pivot(head, len * 0.2, face(0.42, Math.PI, 1)[1] + HR * 0.18, 0), jl = len * 0.72;
  jaw.add(loft([[0, 0, 0], [jl * 0.55, -HR * 0.04, 0], [jl, HR * 0.02 + (tip[1] - tip[2]) - jaw.position.y, 0]], [HR * 0.3, HR * 0.2, HR * 0.12], [HR * 0.68, HR * 0.46, HR * 0.3], { radial: 12, cap: [0.6, 0.8], density: 40 }));
  head.add(strokes(SIDES.map((sz): V[] => [0.97, 0.86, 0.72, 0.6].map((t) => face(t, 2.05, sz)))));   // the line of the mouth
  if (b.muzzle === 'disc') { const d = put(head, new T.Mesh(new T.CylinderGeometry(tip[2] * 1.12, tip[2] * 1.12, 0.018, 18), BASE), tip[0] + 0.012, tip[1]); d.rotation.z = Math.PI / 2; head.add(strokes(SIDES.map((sz) => ring([0, tip[1], 0], tip[2] * 0.24).map(([u, v]): V => [tip[0] + 0.024, v, sz * tip[2] * 0.42 + u])), 1)); }
  else put(head, ell(tip[2] * 0.5, tip[2] * 0.5, tip[3] * 0.8, 10), tip[0] + tip[2] * 0.35, tip[1] + tip[2] * 0.3);
  for (const sz of SIDES) { const q = face(b.trunk ? 0.62 : 0.5, b.trunk ? 1.35 : 1.02, sz, 0.97), e = put(head, eye(HR * (b.trunk ? 0.09 : 0.17), sz), ...q); e.scale.y = 0.85; }

  const ears: T.Group[] = [], [el, ew, lean] = b.ear;
  for (const sz of SIDES) {
    const e = pivot(head, ...(b.trunk ? [b.head[1]![0] - 0.02, HR * 0.55, sz * HR * 0.92] as V : face(0.2, 0.62, sz, 0.94)));
    if (b.trunk) e.add(loft([[0.02, 0.06, 0], [-0.08, -0.02, sz * 0.03], [-0.13, -0.17, sz * 0.05], [-0.07, -0.33, sz * 0.03]], [0.12, 0.2, 0.17, 0.05], [0.012, 0.012, 0.012, 0.008], { ref: [1, 0, 0], radial: 16, cap: [0.9, 0.9] }));
    else { e.add(loft([[0, 0, 0], [0, el * 0.3, 0], [0, el * 0.7, 0], [0, el, 0]], [ew * 0.6, ew, ew * 0.8, ew * 0.12], [ew * 0.4, ew * 0.3, ew * 0.16, ew * 0.05], { ref: [1, 0, 0], radial: 12, cap: [0.5, 0], ringEvery: 2, density: 60 })); e.rotation.set(sz * lean, 0, 0.35); }
    ears.push(e);
  }
  const mouth = put(head, new T.Object3D(), tip[0] + 0.03, tip[1] - tip[2] * 0.6);

  if (b.antlers) for (const sz of SIDES) {
    const A = b.antlers === 'sambar' ? 0.52 : 0.17, w = b.antlers === 'sambar' ? 0.02 : 0.013, base = pivot(head, ...face(0.27, 0.42, sz, 0.95));
    base.rotation.set(sz * 0.42, 0, b.nod + 0.28);
    const beam: V[] = [[0, 0, 0], [0.1 * A, 0.34 * A, sz * 0.1 * A], [0.02 * A, 0.7 * A, sz * 0.16 * A], [0.1 * A, A, sz * 0.06 * A]];
    base.add(limb(beam, [w * 1.25, w, w * 0.8, w * 0.3], { radial: 8, cap: [0.3, 0.9] }));
    if (b.antlers === 'sambar') for (const [from, to] of [[beam[0]!, [0.34 * A, 0.36 * A, sz * 0.02 * A]], [beam[2]!, [-0.16 * A, 1.0 * A, sz * 0.2 * A]]] as [V, V][])
      base.add(limb([from, [(from[0] + to[0]) / 2 + 0.05 * A, (from[1] + to[1]) / 2 - 0.02 * A, (from[2] + to[2]) / 2], to], [w * 0.85, w * 0.65, w * 0.22], { radial: 8, cap: [0, 0.9] }));
  }
  if (b.horns) for (const sz of SIDES) {
    const h = pivot(head, ...face(b.horns === 'gaur' ? 0.2 : 0.26, b.horns === 'gaur' ? 0.75 : 0.35, sz, 0.94));
    h.rotation.z = b.nod;
    if (b.horns === 'gaur') h.add(limb([[0, 0, 0], [-0.01, 0.03, sz * 0.11], [0, 0.13, sz * 0.19], [0.04, 0.25, sz * 0.16], [0.06, 0.31, sz * 0.1]], [0.04, 0.037, 0.029, 0.017, 0.006], { ref: [1, 0, 0], radial: 12, cap: [0.4, 0.9], ringEvery: 1, density: 26 }));
    else h.add(limb([[0, 0, 0], [-0.03, 0.12, sz * 0.012], [-0.13, 0.2, sz * 0.03], [-0.26, 0.17, sz * 0.045], [-0.32, 0.09, sz * 0.05]], [0.04, 0.036, 0.028, 0.017, 0.006], { ref: [0, 0, 1], radial: 12, cap: [0.4, 0.9], ringEvery: 1, density: 34 }));
  }
  const trunk: T.Group[] = [];
  if (b.trunk) {
    let at: T.Object3D = pivot(head, tip[0] - 0.02, tip[1] - 0.04, 0);
    at.rotation.z = b.nod + 0.18;
    for (let i = 0; i < 11; i++) {
      const j = pivot(at, 0, i ? -0.068 : 0, 0), r0 = 0.082 - i * 0.0055;
      j.add(loft([[0, 0.012, 0], [0, -0.074, 0]], [r0, r0 - 0.0055], [r0 * 0.94, (r0 - 0.0055) * 0.94], { ref: [1, 0, 0], radial: 14, cap: [0.5, 0.5], ringEvery: 1, density: 26 }));
      trunk.push(j); at = j;
    }
    put(at, new T.Object3D(), 0, -0.07).add(mouth);
    mouth.position.set(0, 0, 0);
  }
  if (b.tusks) for (const sz of SIDES) {
    if (b.tusks === 'elephant') put(head, limb([[0, 0, 0], [0.09, -0.12, sz * 0.02], [0.22, -0.16, sz * 0.03], [0.34, -0.1, sz * 0.03]], [0.026, 0.024, 0.018, 0.005], { ref: [0, 0, 1], cap: [0.3, 0.9] }), tip[0] - 0.05, tip[1] - 0.06, sz * HR * 0.46);
    else head.add(limb([face(0.84, 1.9, sz), [...face(0.8, 1.5, sz, 1.35)] as V, [...face(0.74, 1.05, sz, 1.4)] as V], [0.013, 0.011, 0.003], { ref: [0, 0, 1], radial: 8, cap: [0.3, 0.9] }));
  }

  const plume = Math.max(...b.tailR) > 0.13, tail = pivot(body, b.tail[0]![0], b.tail[0]![1] - CY, 0);
  tail.add(loft(b.tail.map(([x, y, z]): V => [x - b.tail[0]![0], y - b.tail[0]![1], z]), b.tailR, undefined, { ref: [0, 0, 1], radial: plume ? 20 : 12, cap: [0.5, 0.9], ringEvery: plume ? 6 : 2 }));

  return {
    root, mouth,
    update(t, lv) {
      const br = Math.sin(t * 1.7);
      torso.scale.set(1, 1 + br * 0.01 + lv * 0.03, 1 + br * 0.014 + lv * 0.04);
      neck.rotation.z = lv * (b.callHead ?? 0.4) + Math.sin(t * 0.5) * 0.03;
      head.rotation.y = Math.sin(t * 0.37) * 0.32 * (1 - lv);
      head.rotation.z = -b.nod + lv * 0.25 + Math.sin(t * 0.43) * 0.03;
      jaw.rotation.z = -lv * 0.42;
      ears.forEach((e, i) => { const sz = i ? -1 : 1; e.rotation.y = b.trunk ? sz * (0.42 + Math.sin(t * 1.2) * 0.14 + lv * 0.4) : Math.max(0, Math.sin(t * 0.9 + i * 2)) ** 12 * 0.6; });
      tail.rotation.y = Math.sin(t * 1.6) * (plume ? 0.05 : 0.16);
      trunk.forEach((j, i) => { j.rotation.z = 0.03 + i * 0.012 + Math.sin(t * 0.8 + i * 0.45) * 0.04 + lv * 0.4 * (i / 10 + 0.3); });
      legs.forEach((l, i) => { l.rotation.z = Math.sin(t * 0.6 + i) * 0.006; });
    },
  };
}

// ---------------------------------------------------------------- frogs and toads
function frog(kind: 'frog' | 'toad' | 'bullfrog'): Rig {
  const toad = kind === 'toad', bull = kind === 'bullfrog';
  // sitting as frogs do: rump on the ground, chest up on the arms, head level. frog: slender, folds down the back, toe
  // discs. toad: squat and warty, a gland behind each eye. bullfrog: broad and flat-headed, a sac on each side.
  const W = toad ? 1.06 : bull ? 1.14 : 0.9, K = toad ? 0.84 : bull ? 1 : 1.1, CY = 0.52;
  const root = new T.Group(), body = pivot(root, 0, CY, 0);
  const spine = ([[-0.84, 0.23], [-0.62, 0.35], [-0.27, 0.5], [0.12, 0.61], [0.44, 0.69], [0.69, 0.735], [toad ? 0.88 : 0.9, 0.735], [toad ? 0.98 : 1.03, 0.715]] as const).map(([x, y]): V => [x, y - CY, 0]);
  const ry = [0.12, 0.25, toad ? 0.36 : 0.32, toad ? 0.36 : 0.315, 0.27, 0.21, toad ? 0.165 : 0.135, toad ? 0.11 : 0.07];
  const rz = [0.16, 0.35, 0.5, 0.53, 0.5, 0.45, toad ? 0.36 : 0.31, toad ? 0.22 : 0.16].map((v) => v * W);
  const torso = put(body, loft(spine, ry, rz, { cap: [0.8, 0.8], radial: 24, density: 26 }));
  const on = skin(spine, ry, rz);
  const eyes: T.Group[] = [], er = toad ? 0.115 : bull ? 0.12 : 0.13, marks: V[][] = [];
  for (const sz of SIDES) {
    const q = on(0.665, 0.88, sz, 1), e = pivot(body, q[0], q[1], q[2]);
    e.add(eye(er, sz, true));
    e.add(strokes([Array.from({ length: 7 }, (_, k): V => { const a = 0.15 + (k / 6) * 2.85; return [Math.cos(a) * er * 1.06, Math.sin(a) * er * 0.92, sz * er * 0.42]; })], 3));   // the upper lid
    eyes.push(e);
    marks.push([0.995, 0.93, 0.84, 0.74, 0.64].map((t, i) => on(t, 1.9 - i * 0.02, sz)));   // the mouth
    marks.push([on(0.965, 0.7, sz), on(0.955, 0.78, sz)]);   // nostril
    if (toad) put(body, ell(0.2, 0.075, 0.1, 14), ...on(0.53, 0.72, sz, 0.98)).rotation.set(-sz * 0.5, sz * 0.25, 0);   // the gland behind the eye
    else { const c = on(0.57, 1.4, sz, 1.02); marks.push(ring(c, bull ? 0.11 : 0.075)); marks.push(ring(c, bull ? 0.045 : 0.03)); }   // eardrum
    if (kind === 'frog') marks.push([0.6, 0.5, 0.38, 0.26, 0.14].map((t) => on(t, 0.74, sz, 1.02)));   // fold down the back
    if (bull) for (const a of [0.25, 0.6, 0.95]) marks.push([0.5, 0.36, 0.22].map((t) => on(t, a, sz, 1.02)));
  }
  body.add(strokes(marks, 4));
  if (toad) for (let i = 0; i < 46; i++) { const q = on(0.12 + ((i * 0.618) % 1) * 0.42, ((i * 0.382) % 1) * 1.45, i % 2 ? 1 : -1, 1); put(body, ell(0.03 + (i % 3) * 0.008, 0.026, 0.03 + (i % 3) * 0.008, 6), ...q); }   // warts

  const toes: V[][] = [], pad = (p: V) => { if (kind === 'frog') put(root, ell(0.027, 0.014, 0.027, 8), p[0], 0.016, p[2]); };
  for (const sz of SIDES) {
    const z = (v: number) => sz * v * W;
    root.add(limb([[0.38, 0.5, z(0.34)], [0.37, 0.3, z(0.62)], [0.6, 0.06, z(0.54)]], [0.115, 0.08, 0.05], { cap: [0.6, 0.6], radial: 14 }));
    for (const [d, l] of [[-0.9, 0.17], [-0.3, 0.21], [0.25, 0.22], [0.8, 0.18]] as const) { const end: V = [0.62 + Math.cos(d) * l, 0.014, z(0.54) + Math.sin(d) * l]; toes.push([[0.6, 0.035, z(0.54)], end]); pad(end); }
    // the folded hind leg: thigh out to the knee, shin back, long foot forward again
    const hip: V = [-0.5, 0.33, z(0.26)], knee: V = [0.1 * K, 0.31, z(0.86)], ankle: V = [-0.62 * K, 0.1, z(0.8)], ball: V = [-0.2 * K, 0.045, z(0.98)];
    root.add(limb([hip, [-0.2, 0.42, z(0.6)], knee], [0.17, 0.165, 0.09], { ref: [0, 1, 0], cap: [0.6, 0.7], radial: 16 }));
    root.add(limb([knee, [-0.24 * K, 0.23, z(0.93)], ankle], [0.09, 0.1, 0.05], { ref: [0, 1, 0], cap: [0.7, 0.7], radial: 14 }));
    root.add(limb([ankle, [-0.42 * K, 0.065, z(0.9)], ball], [0.05, 0.046, 0.05], { ref: [0, 1, 0], cap: [0.7, 0.7] }));
    const tips = ([[-0.75, 0.24], [-0.4, 0.34], [-0.08, 0.43], [0.24, 0.46], [0.6, 0.3]] as const).map(([d, l]): V => [ball[0] + Math.cos(d) * l * K, 0.012, ball[2] + sz * Math.sin(d) * l * K]);
    for (const end of tips) { toes.push([[ball[0], 0.04, ball[2]], end]); pad(end); }
    // the web between the toes, scooped at the edge
    const tri: number[] = [];
    for (let i = 0; i < tips.length - 1; i++) { const [a, b2] = [tips[i]!, tips[i + 1]!], mid: V = [ball[0] + ((a[0] + b2[0]) / 2 - ball[0]) * 0.72, 0.01, ball[2] + ((a[2] + b2[2]) / 2 - ball[2]) * 0.72]; tri.push(ball[0], 0.03, ball[2], ...a, ...mid, ball[0], 0.03, ball[2], ...mid, ...b2); toes.push([a, mid, b2]); }
    const web = new T.BufferGeometry().setAttribute('position', new T.Float32BufferAttribute(tri, 3)); web.computeVertexNormals();
    root.add(new T.Mesh(web, BASE));
  }
  root.add(strokes(toes, 2));
  const sacs: T.Mesh[] = [];
  if (bull) for (const sz of SIDES) sacs.push(put(body, ell(0.23, 0.21, 0.21, 20), 0.6, 0.0, sz * 0.5 * W));
  else sacs.push(put(body, ell(0.31, 0.26, 0.33, 22), 0.72, -0.05, 0));
  const sacBase = sacs[0]!.scale.clone(), mouth = put(body, new T.Object3D(), 0.92, 0.06);
  return {
    root, mouth,
    update(t, lv) {
      const k = 0.32 + lv * 0.92 + (1 - lv) * Math.sin(t * 8) * 0.03;   // the throat keeps pulsing between calls
      sacs.forEach((m) => m.scale.set(sacBase.x * k, sacBase.y * k, sacBase.z * k));
      torso.scale.set(1, 1 - lv * 0.05 + Math.sin(t * 1.4) * 0.012, 1 - lv * 0.05);
      const blink = Math.sin(t * 0.8) > 0.996 ? 0.12 : 1;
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
  at.rotation.y = hood ? -0.7 : -0.25;
  const n = hood ? 9 : 7, bend = (i: number) => (hood ? [0.5, 0.12, 0, -0.06, -0.1, -0.1, -0.08, -0.06, 0] : [0.75, 0.1, -0.1, -0.22, -0.25, -0.2, -0.1])[i]!;
  for (let i = 0; i < n; i++) {
    const j = pivot(at, 0, i ? 0.15 : 0, 0), r = 0.125 - i * 0.005;
    j.rotation.z = bend(i);
    j.add(loft([[0, -0.03, 0], [0, 0.17, 0]], [r, r - 0.004], [r, r - 0.004], { ref: [1, 0, 0], radial: 14, cap: [0.5, 0.5], ringEvery: 2 }));
    neck.push(j); at = j;
  }
  const head = pivot(at, 0, 0.16, 0); head.rotation.z = hood ? 0.12 : -0.15;
  head.add(loft([[-0.1, 0, 0], [0.06, 0.02, 0], [0.24, 0.01, 0], [0.37, -0.02, 0]], [0.09, 0.1, 0.075, 0.04], [0.11, 0.155, 0.115, 0.055], { cap: [0.8, 0.8], radial: 18, density: 40 }));
  for (const sz of SIDES) put(head, eye(0.036, sz), 0.19, 0.065, sz * 0.105);
  head.add(strokes(SIDES.map((sz): V[] => [[0.39, -0.03, sz * 0.02], [0.24, -0.035, sz * 0.112], [0.06, -0.03, sz * 0.15]])));   // the mouth
  if (hood) {
    const h = pivot(neck[5]!, 0, 0, 0), wide = [0.13, 0.27, 0.37, 0.3, 0.14], spine: V[] = [[0, -0.18, 0], [0, 0.0, 0], [0.01, 0.2, 0], [0.03, 0.38, 0], [0.05, 0.52, 0]];
    h.add(loft(spine, [0.07, 0.05, 0.045, 0.05, 0.07], wide, { ref: [1, 0, 0], radial: 20, cap: [0.6, 0.6], ringEvery: 2 }));
    h.add(strokes([ring([0, 0, 0], 0.07), ring([0, 0, 0], 0.07)].map((c, i) => c.map(([u, v]): V => [-0.055, 0.25 + v, (i ? -1 : 1) * 0.12 + u])), 1));   // the spectacle mark on the back
    h.add(strokes([0, 0.08, 0.16, 0.24, 0.32].map((y): V[] => [-1, -0.5, 0, 0.5, 1].map((k): V => [0.055, y - Math.abs(k) * 0.03, k * 0.24])), 3));   // belly scales
  }
  const tongue = pivot(head, 0.38, -0.02, 0);
  tongue.add(strokes([[[0, 0, 0], [0.16, 0, 0], [0.24, 0, 0.035]], [[0.16, 0, 0], [0.24, 0, -0.035]]], 1));
  const mouth = put(head, new T.Object3D(), 0.4, 0);
  return {
    root, mouth,
    update(t) {
      neck.forEach((j, i) => { j.rotation.x = i ? Math.sin(t * 0.9 + i * 0.5) * 0.03 : 0; j.rotation.z = bend(i) + Math.sin(t * 0.7 + i * 0.4) * 0.022; });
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
  neck.add(loft([[-0.03, -0.12, 0], [0.02, 0.06, 0], [0.04, 0.16, 0]], [0.2, 0.13, 0.12], [0.22, 0.14, 0.12], { ref: [1, 0, 0], radial: 14 }));
  const head = pivot(neck, 0.05, 0.2, 0);
  head.add(loft([[-0.1, 0.055, 0], [-0.01, 0.075, 0], [0.08, 0.04, 0], [0.125, 0, 0]], [0.1, 0.155, 0.16, 0.125], [0.105, 0.14, 0.135, 0.11], { cap: [0.85, 0.35], radial: 20, density: 40 }));
  head.add(loft([[0.09, -0.05, 0], [0.16, -0.065, 0], [0.205, -0.075, 0]], [0.088, 0.07, 0.048], [0.09, 0.076, 0.054], { cap: [0.4, 0.8], radial: 14, density: 44 }));
  head.add(strokes([[[0.12, 0.09, -0.1], [0.158, 0.1, -0.05], [0.163, 0.09, 0], [0.158, 0.1, 0.05], [0.12, 0.09, 0.1]], [[0.236, -0.045, -0.016], [0.243, -0.06, 0], [0.236, -0.045, 0.016]], [[0.195, -0.105, -0.045], [0.238, -0.102, 0], [0.195, -0.105, 0.045]]]));   // brow, nose, mouth
  const hair: V[][] = [];
  if (p.ruff) for (let i = 0; i < 34; i++) { const a = -2.5 + (i / 33) * 5, l = 0.09 + (i % 3) * 0.018; hair.push([[0.09, 0.035 + Math.cos(a) * 0.15, Math.sin(a) * 0.13], [0.06, 0.035 + Math.cos(a) * (0.155 + l * 0.8), Math.sin(a) * (0.135 + l * 0.8)], [-0.01, 0.035 + Math.cos(a) * (0.17 + l * 1.1), Math.sin(a) * (0.15 + l * 1.1)]]); }
  if (p.crest) for (let i = 0; i < 9; i++) hair.push([[0.03 - i * 0.016, 0.215, (i - 4) * 0.016], [0.05 - i * 0.02, 0.31, (i - 4) * 0.018]]);
  if (!p.ruff) for (let i = 0; i < 18; i++) { const a = (i / 18) * 6.2832; hair.push([[-0.01, 0.235, 0], [-0.01 + Math.cos(a) * 0.075, 0.24, Math.sin(a) * 0.075], [-0.01 + Math.cos(a) * 0.125, 0.205, Math.sin(a) * 0.12]]); }   // the bonnet
  head.add(strokes(hair, 2));
  for (const sz of SIDES) { put(head, eye(0.027, sz), 0.14, 0.05, sz * 0.055).rotation.y = -sz * 0.75; put(head, ell(0.02, 0.045, 0.026, 12), -0.01, 0.03, sz * 0.147); }
  const jaw = pivot(head, 0.1, -0.12, 0);
  jaw.add(loft([[0, 0, 0], [0.12, -0.005, 0]], [0.035, 0.026], [0.085, 0.055], { cap: [0.6, 0.8], radial: 12 }));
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
  const mouth = put(head, new T.Object3D(), 0.25, -0.09);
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
const CAT: Beast = {
  body: [[-0.78, 0.76, 0.58, 0.07], [-0.68, 0.9, 0.47, 0.15], [-0.48, 0.95, 0.46, 0.185], [-0.22, 0.9, 0.47, 0.18], [0.04, 0.89, 0.42, 0.195], [0.28, 0.95, 0.38, 0.2], [0.46, 0.94, 0.4, 0.18], [0.6, 0.84, 0.49, 0.12]],
  neck: [[0.44, 0.73, 0.21, 0.16], [0.62, 0.85, 0.17, 0.135], [0.77, 0.96, 0.135, 0.12]],
  head: [[-0.06, 0.01, 0.1, 0.095], [0.03, 0.025, 0.125, 0.118], [0.12, 0.01, 0.108, 0.1], [0.2, -0.02, 0.078, 0.078], [0.255, -0.035, 0.055, 0.058]], nod: 0.12,
  front: 0.4, back: -0.56, stance: 0.115, shin: 0.045, foot: 'paw', ear: [0.075, 0.045, 0.45],
  tail: [[-0.76, 0.82, 0], [-0.93, 0.62, 0], [-1.12, 0.4, 0], [-1.36, 0.32, 0.02], [-1.58, 0.42, 0.05]], tailR: [0.05, 0.042, 0.038, 0.038, 0.034], callHead: 0.3,
};
const SQUIRREL: Beast = {
  body: [[-1.0, 0.75, 0.34, 0.12], [-0.86, 1.08, 0.18, 0.28], [-0.52, 1.24, 0.13, 0.35], [-0.12, 1.18, 0.15, 0.34], [0.28, 1.05, 0.2, 0.3], [0.6, 0.98, 0.3, 0.24], [0.78, 0.9, 0.42, 0.15]],
  neck: [[0.58, 0.7, 0.25, 0.2], [0.8, 0.86, 0.21, 0.185], [0.94, 0.96, 0.18, 0.17]],
  head: [[-0.1, 0.01, 0.15, 0.14], [0.05, 0.03, 0.2, 0.175], [0.2, 0, 0.165, 0.14], [0.34, -0.05, 0.1, 0.09], [0.42, -0.07, 0.06, 0.055]], nod: 0.16,
  front: 0.52, back: -0.62, stance: 0.24, shin: 0.055, foot: 'paw', ear: [0.17, 0.075, 0.5],
  tail: [[-0.95, 0.62, 0], [-1.32, 0.85, 0], [-1.42, 1.5, 0], [-1.18, 2.1, 0], [-0.78, 2.3, 0]], tailR: [0.12, 0.27, 0.33, 0.29, 0.16], coat: 'backlines', callHead: 0.25,
};
const BEASTS = {
  deer: {
    body: [[-0.6, 0.88, 0.7, 0.07], [-0.52, 0.97, 0.57, 0.16], [-0.35, 1.0, 0.55, 0.2], [-0.12, 0.98, 0.54, 0.2], [0.1, 0.98, 0.49, 0.21], [0.3, 1.03, 0.46, 0.2], [0.46, 0.98, 0.51, 0.16], [0.57, 0.86, 0.62, 0.09]],
    neck: [[0.36, 0.79, 0.26, 0.15], [0.54, 0.99, 0.19, 0.115], [0.69, 1.22, 0.13, 0.09], [0.77, 1.38, 0.1, 0.078]],
    head: [[-0.06, 0, 0.075, 0.062], [0.03, 0.015, 0.094, 0.077], [0.13, 0, 0.083, 0.066], [0.25, -0.02, 0.057, 0.046], [0.35, -0.035, 0.044, 0.04]], nod: 0.38,
    front: 0.33, back: -0.42, stance: 0.105, shin: 0.031, foot: 'hoof', ear: [0.18, 0.05, 0.95],
    tail: [[-0.59, 0.84, 0], [-0.65, 0.76, 0], [-0.67, 0.64, 0]], tailR: [0.035, 0.045, 0.02], antlers: 'sambar',
  },
  muntjac: {
    body: [[-0.62, 0.92, 0.72, 0.07], [-0.53, 1.03, 0.57, 0.17], [-0.34, 1.08, 0.54, 0.2], [-0.1, 1.05, 0.52, 0.205], [0.12, 1.0, 0.48, 0.2], [0.31, 0.99, 0.47, 0.185], [0.46, 0.91, 0.53, 0.14], [0.55, 0.8, 0.62, 0.08]],
    neck: [[0.36, 0.77, 0.21, 0.135], [0.54, 0.95, 0.15, 0.1], [0.68, 1.13, 0.105, 0.08]],
    head: [[-0.06, 0, 0.082, 0.07], [0.04, 0.015, 0.102, 0.085], [0.14, 0, 0.088, 0.072], [0.26, -0.025, 0.058, 0.047], [0.34, -0.04, 0.042, 0.038]], nod: 0.3,
    front: 0.33, back: -0.43, stance: 0.1, shin: 0.03, foot: 'hoof', ear: [0.16, 0.05, 0.75],
    tail: [[-0.6, 0.88, 0], [-0.68, 0.82, 0], [-0.72, 0.68, 0]], tailR: [0.035, 0.05, 0.02], antlers: 'muntjac',
  },
  gaur: {
    body: [[-0.74, 0.72, 0.52, 0.08], [-0.64, 0.8, 0.42, 0.18], [-0.44, 0.82, 0.39, 0.225], [-0.2, 0.84, 0.35, 0.24], [0.02, 0.96, 0.31, 0.245], [0.24, 1.02, 0.29, 0.235], [0.42, 0.98, 0.31, 0.21], [0.57, 0.84, 0.39, 0.15], [0.66, 0.7, 0.48, 0.08]],
    neck: [[0.44, 0.67, 0.29, 0.18], [0.62, 0.76, 0.23, 0.145], [0.79, 0.84, 0.165, 0.12]],
    head: [[-0.07, 0.01, 0.11, 0.095], [0.04, 0.02, 0.13, 0.108], [0.16, 0, 0.105, 0.088], [0.29, -0.025, 0.082, 0.074], [0.38, -0.04, 0.072, 0.074]], nod: 0.55,
    front: 0.38, back: -0.52, stance: 0.13, shin: 0.044, foot: 'hoof', ear: [0.15, 0.055, 1.25],
    tail: [[-0.73, 0.7, 0], [-0.8, 0.56, 0], [-0.81, 0.36, 0], [-0.8, 0.24, 0]], tailR: [0.028, 0.02, 0.018, 0.034], horns: 'gaur', callHead: 0.22,
  },
  tahr: {
    body: [[-0.6, 0.86, 0.62, 0.07], [-0.51, 0.97, 0.5, 0.18], [-0.32, 1.0, 0.47, 0.22], [-0.08, 0.98, 0.43, 0.23], [0.14, 1.0, 0.4, 0.23], [0.32, 1.05, 0.4, 0.21], [0.46, 0.99, 0.46, 0.17], [0.57, 0.85, 0.58, 0.09]],
    neck: [[0.37, 0.8, 0.27, 0.165], [0.55, 0.97, 0.2, 0.135], [0.69, 1.13, 0.14, 0.105]],
    head: [[-0.06, 0.01, 0.085, 0.07], [0.03, 0.02, 0.105, 0.085], [0.13, 0, 0.09, 0.074], [0.23, -0.025, 0.066, 0.056], [0.31, -0.04, 0.05, 0.046]], nod: 0.42,
    front: 0.33, back: -0.42, stance: 0.12, shin: 0.04, foot: 'hoof', ear: [0.12, 0.036, 1.1],
    tail: [[-0.59, 0.82, 0], [-0.65, 0.76, 0], [-0.67, 0.68, 0]], tailR: [0.03, 0.036, 0.016], horns: 'tahr',
  },
  boar: {
    body: [[-0.74, 0.68, 0.5, 0.07], [-0.64, 0.8, 0.38, 0.16], [-0.44, 0.89, 0.31, 0.205], [-0.2, 0.95, 0.28, 0.225], [0.04, 1.0, 0.27, 0.23], [0.25, 1.02, 0.28, 0.22], [0.42, 0.95, 0.32, 0.2], [0.55, 0.84, 0.38, 0.17]],
    neck: [[0.36, 0.63, 0.33, 0.205], [0.54, 0.62, 0.27, 0.18], [0.68, 0.59, 0.21, 0.15]],
    head: [[-0.05, 0.01, 0.17, 0.13], [0.07, 0.01, 0.155, 0.118], [0.21, -0.02, 0.108, 0.085], [0.35, -0.05, 0.075, 0.062], [0.47, -0.065, 0.064, 0.058]], nod: 0.36,
    front: 0.34, back: -0.52, stance: 0.115, shin: 0.036, foot: 'hoof', ear: [0.16, 0.055, 0.35],
    tail: [[-0.73, 0.64, 0], [-0.81, 0.52, 0], [-0.82, 0.38, 0], [-0.8, 0.3, 0]], tailR: [0.02, 0.014, 0.012, 0.022], muzzle: 'disc', tusks: 'boar', coat: 'bristles', callHead: 0.18,
  },
  elephant: {
    body: [[-0.6, 0.72, 0.46, 0.12], [-0.51, 0.86, 0.38, 0.23], [-0.32, 0.98, 0.34, 0.285], [-0.08, 1.04, 0.32, 0.305], [0.14, 1.02, 0.32, 0.295], [0.32, 0.96, 0.35, 0.255], [0.45, 0.88, 0.43, 0.19]],
    neck: [[0.34, 0.74, 0.27, 0.22], [0.47, 0.83, 0.24, 0.2], [0.56, 0.89, 0.21, 0.185]],
    head: [[-0.07, 0.03, 0.2, 0.17], [0.05, 0.05, 0.235, 0.19], [0.17, -0.03, 0.2, 0.155], [0.26, -0.13, 0.125, 0.105]], nod: 0.06,
    front: 0.31, back: -0.4, stance: 0.165, shin: 0.085, foot: 'pillar', ear: [0.4, 0.2, 0],
    tail: [[-0.6, 0.7, 0], [-0.67, 0.55, 0], [-0.68, 0.36, 0], [-0.67, 0.27, 0]], tailR: [0.032, 0.02, 0.014, 0.024], trunk: true, tusks: 'elephant', callHead: 0.2,
  },
  tiger: { ...CAT, coat: 'stripes' }, leopard: { ...CAT, coat: 'rosettes' }, cat: CAT,
  civet: {
    body: [[-0.95, 0.76, 0.56, 0.07], [-0.83, 0.93, 0.42, 0.16], [-0.56, 1.0, 0.38, 0.2], [-0.2, 0.95, 0.38, 0.205], [0.14, 0.9, 0.36, 0.205], [0.44, 0.88, 0.36, 0.19], [0.66, 0.8, 0.42, 0.15], [0.78, 0.71, 0.5, 0.09]],
    neck: [[0.56, 0.64, 0.2, 0.155], [0.76, 0.74, 0.165, 0.135], [0.92, 0.82, 0.14, 0.12]],
    head: [[-0.07, 0, 0.115, 0.1], [0.05, 0.01, 0.138, 0.118], [0.19, -0.02, 0.1, 0.084], [0.31, -0.05, 0.065, 0.055], [0.38, -0.06, 0.045, 0.042]], nod: 0.14,
    front: 0.5, back: -0.68, stance: 0.125, shin: 0.046, foot: 'paw', ear: [0.1, 0.06, 0.55],
    tail: [[-0.93, 0.7, 0], [-1.25, 0.5, 0], [-1.65, 0.34, 0.03], [-2.05, 0.36, 0.06], [-2.35, 0.55, 0.06]], tailR: [0.075, 0.075, 0.07, 0.06, 0.035], coat: 'spots',
  },
  canid: {
    body: [[-0.62, 0.84, 0.66, 0.06], [-0.55, 0.93, 0.55, 0.13], [-0.36, 0.97, 0.52, 0.16], [-0.12, 0.95, 0.51, 0.165], [0.1, 0.96, 0.44, 0.18], [0.3, 1.0, 0.41, 0.175], [0.45, 0.95, 0.46, 0.14], [0.55, 0.85, 0.57, 0.08]],
    neck: [[0.36, 0.78, 0.21, 0.145], [0.55, 0.95, 0.16, 0.12], [0.69, 1.08, 0.12, 0.1]],
    head: [[-0.06, 0, 0.09, 0.082], [0.03, 0.02, 0.112, 0.1], [0.13, 0, 0.088, 0.078], [0.25, -0.03, 0.058, 0.05], [0.36, -0.04, 0.045, 0.042]], nod: 0.16,
    front: 0.32, back: -0.43, stance: 0.095, shin: 0.036, foot: 'paw', ear: [0.15, 0.055, 0.35],
    tail: [[-0.61, 0.82, 0], [-0.75, 0.68, 0], [-0.84, 0.47, 0], [-0.86, 0.26, 0]], tailR: [0.04, 0.07, 0.078, 0.03], callHead: 0.5,
  },
  squirrel: SQUIRREL,
  giant_squirrel: { ...SQUIRREL, coat: undefined, ear: [0.22, 0.08, 0.45], tail: [[-0.95, 0.62, 0], [-1.45, 0.75, 0], [-1.72, 1.35, 0], [-1.6, 2.1, 0], [-1.2, 2.55, 0]], tailR: [0.13, 0.32, 0.4, 0.36, 0.2] },
} satisfies Record<string, Beast>;

export function build(plan: Plan): Rig {
  switch (plan) {
    case 'frog': case 'toad': case 'bullfrog': return frog(plan);
    case 'cricket': case 'katydid': case 'cicada': return insect(plan);
    case 'deer': case 'muntjac': case 'gaur': case 'tahr': case 'boar': case 'elephant': case 'tiger': case 'leopard': case 'cat':
    case 'civet': case 'canid': case 'squirrel': case 'giant_squirrel': return beast(BEASTS[plan]);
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
export function fit(rig: Rig, size = 3.1) {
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
