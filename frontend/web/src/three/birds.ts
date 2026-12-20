// Hologram birds over the forest. Every ~2 s a lone bird hops from one tree to another, every ~6.5 s one takes off
// from the ground and climbs out of view (both small, as seen from far away). Now and then (every 14–32 s, random) a flock of 7–16 small kite-like birds enters
// from a random side in a random formation (V, echelon, line abreast, string, loose cluster or tight ball), flies a gently curving path just above the canopy (following the land, rising over the hill), and leaves.
// Each bird is a glowing green outline over a dark see-through silhouette (so it stands out from the canopy): head, body, forked tail, and two-part wings (arm + hand) that
// bend at the shoulder and the wrist. The wing beat runs in the vertex shader: the hand lags the arm, the tips
// sweep back on the upstroke, the body bobs, and birds alternate flapping with glides. Birds bank into turns and
// pitch up when climbing. Instanced from a fixed pool; motion follows real elapsed time (frame-rate independent).
import * as T from 'three';

const POOL = 72;

const VERT = /* glsl */ `
  attribute float aSeg;                       // 0 body/tail, 1 arm (rotates at the shoulder), 2 hand (also at the wrist)
  attribute vec4 iPosA;                       // xyz position, w alpha
  attribute vec4 iRot;                        // heading, bank, pitch, size
  attribute vec2 iFlap;                       // phase offset, beat speed
  uniform float uTime;
  varying float vA; varying vec3 vW;
  const float SHOULDER = 0.08, WRIST = 0.62;
  vec2 rot(vec2 v, float a) { float c = cos(a), s = sin(a); return vec2(c * v.x - s * v.y, s * v.x + c * v.y); }
  void main() {
    vec3 p = position;
    float ph = uTime * iFlap.y + iFlap.x;
    float glide = smoothstep(-0.25, 0.25, sin(uTime * 0.33 + iFlap.x * 1.7));   // 1 = flapping, 0 = gliding
    float amp = mix(0.05, 0.52, glide);                                           // about ±30° at full beat
    float arm = 0.1 + amp * sin(ph);                                              // + up, − down (slight dihedral)
    float hand = amp * 0.6 * sin(ph - 0.9);                                       // the hand follows the arm
    float sweep = amp * 0.55 * max(0.0, cos(ph));                                 // tips fold back on the upstroke
    float side = sign(p.x), u = abs(p.x);
    if (aSeg > 1.5) {                                                             // hand: wrist first, then shoulder
      vec2 uz = rot(vec2(u - WRIST, p.z), sweep); u = WRIST + uz.x; p.z = uz.y;
      vec2 uy = rot(vec2(u - WRIST, p.y), hand); u = WRIST + uy.x; p.y = uy.y;
    }
    if (aSeg > 0.5) { vec2 uy = rot(vec2(u - SHOULDER, p.y), arm); u = SHOULDER + uy.x; p.y = uy.y; }
    p.x = side * u;
    p.y -= 0.1 * amp * cos(ph);                                                  // the body rides each stroke
    p *= iRot.w;
    p.yz = rot(p.yz, -iRot.z);                                                    // pitch: nose up when climbing
    p.xy = rot(p.xy, iRot.y);                                                     // bank into the turn
    float c = cos(iRot.x), s = sin(iRot.x);
    p = vec3(c * p.x + s * p.z, p.y, -s * p.x + c * p.z) + iPosA.xyz;             // heading, then place
    vec4 w = modelMatrix * vec4(p, 1.0);
    vW = w.xyz; vA = iPosA.w;
    gl_Position = projectionMatrix * viewMatrix * w;
  }`;

const FRAG = /* glsl */ `
  uniform vec3 uColor; uniform float uI, uK;   // lines: glowing colour; fill: dark silhouette that cuts the canopy out
  varying float vA; varying vec3 vW;
  void main() {
    float fade = 1.0 - smoothstep(220.0, 340.0, length(cameraPosition - vW));
    gl_FragColor = vec4(uColor, uK * vA * fade * uI);
  }`;

// ---- the bird, nose along +z, right wing (x > 0) mirrored to the left; [x, y, z, seg] ----
type V = [number, number, number, number];
const R = {
  sl: [0.08, 0, 0.32, 1], st: [0.08, 0, -0.12, 1],        // shoulder: leading / trailing edge
  el: [0.62, 0.02, 0.4, 1], et: [0.62, 0, 0.0, 1],        // wrist (end of the arm): leading / trailing
  wl: [0.95, 0.02, 0.34, 2], tip: [1.38, 0, 0.02, 2],     // hand: leading edge, wing tip
  p1: [1.14, 0, -0.14, 2], p2: [0.88, 0, -0.1, 2],        // primary feathers along the trailing edge
} satisfies Record<string, V>;
const B = {
  beak: [0, 0, 0.98, 0], head: [0, 0.02, 0.78, 0],
  chestL: [-0.1, 0, 0.3, 0], chestR: [0.1, 0, 0.3, 0], rump: [0, 0, -0.42, 0],
  tailL: [-0.22, 0, -0.9, 0], tailR: [0.22, 0, -0.9, 0], fork: [0, 0, -0.74, 0],
} satisfies Record<string, V>;
type Wing = { [K in keyof typeof R]: V };
const wing = (s: 1 | -1): Wing => Object.fromEntries(Object.entries(R).map(([k, v]) => [k, [s * v[0], v[1], v[2], v[3]]])) as Wing;
const WINGS = [wing(1), wing(-1)];

const LINES: V[][] = [
  [B.beak, B.head], [B.head, B.chestL], [B.head, B.chestR],
  [B.chestL, B.rump], [B.chestR, B.rump], [B.rump, B.tailL], [B.rump, B.tailR], [B.tailL, B.fork], [B.tailR, B.fork],
  ...WINGS.flatMap((w) => [
    [w.sl, w.el], [w.el, w.wl], [w.wl, w.tip],                        // leading edge
    [w.st, w.et], [w.et, w.p2], [w.p2, w.p1], [w.p1, w.tip],          // trailing edge
  ]),
];
const FILL: V[][] = [
  [B.head, B.chestL, B.chestR], [B.chestL, B.chestR, B.rump], [B.rump, B.tailL, B.fork], [B.rump, B.fork, B.tailR],
  ...WINGS.flatMap((w) => [[w.sl, w.el, w.et], [w.sl, w.et, w.st], [w.el, w.wl, w.p2], [w.el, w.p2, w.et], [w.wl, w.tip, w.p1], [w.wl, w.p1, w.p2]]),
];

type Bird = { slot: number; lat: number; back: number; up: number; ph: number; w: [number, number, number]; size: number; beat: number };
// a lone bird: 'hop' = tree to tree in a short arc; 'rise' = takes off from the ground and climbs out of view
type Solo = { slot: number; kind: 'hop' | 'rise'; t0: number; dur: number; a: [number, number, number]; dx: number; dz: number; dist: number; peak: number; size: number; ph: number; beat: number };
type Flock = { x: number; z: number; alt: number; yOff: number; h: number; h0: number; turnA: number; turnW: number; turnP: number; speed: number; age: number; bank: number; pitch: number; birds: Bird[] };

export class Flocks {
  private mats: T.ShaderMaterial[] = [];
  private posA = new Float32Array(POOL * 4); private rotA = new Float32Array(POOL * 4); private flapA = new Float32Array(POOL * 2);
  private attrs: T.InstancedBufferAttribute[] = [];
  private free = Array.from({ length: POOL }, (_, i) => i);
  private flocks: Flock[] = [];
  private next = 6; private last = -1;
  private solos: Solo[] = [];
  private nextHop = 1.5; private nextRise = 4;
  readonly object = new T.Group();

  constructor(color: T.Color, shadow: string, private ground: (x: number, z: number) => number, private rnd: () => number = Math.random) {
    const dyn = (a: Float32Array, n: number) => { const b = new T.InstancedBufferAttribute(a, n); b.setUsage(T.DynamicDrawUsage); this.attrs.push(b); return b; };
    const [iPosA, iRot, iFlap] = [dyn(this.posA, 4), dyn(this.rotA, 4), dyn(this.flapA, 2)];
    const make = (verts: V[], k: number, lines: boolean, col: T.Color) => {
      const g = new T.InstancedBufferGeometry();
      g.setAttribute('position', new T.Float32BufferAttribute(verts.flatMap((v) => [v[0], v[1], v[2]]), 3));
      g.setAttribute('aSeg', new T.Float32BufferAttribute(verts.map((v) => v[3]), 1));
      g.setAttribute('iPosA', iPosA); g.setAttribute('iRot', iRot); g.setAttribute('iFlap', iFlap);
      g.instanceCount = POOL;
      const m = new T.ShaderMaterial({
        uniforms: { uColor: { value: col }, uTime: { value: 0 }, uI: { value: 1 }, uK: { value: k } },
        vertexShader: VERT, fragmentShader: FRAG, transparent: true, depthWrite: false, side: T.DoubleSide,
        blending: lines ? T.AdditiveBlending : T.NormalBlending,
      });
      const o = lines ? new T.LineSegments(g, m) : new T.Mesh(g, m);
      o.frustumCulled = false; o.renderOrder = lines ? 4 : 3;
      this.mats.push(m); this.object.add(o);
    };
    make(FILL.flat(), 0.72, false, new T.Color(shadow));
    make(LINES.flat(), 1, true, color);
  }

  private spawn() {
    const n = 7 + Math.floor(this.rnd() * 10);
    if (this.free.length < n) return;
    const from = this.rnd() * Math.PI * 2, x = Math.sin(from) * 215, z = Math.cos(from) * 215;
    const h0 = Math.atan2(-x, -z) + (this.rnd() - 0.5) * 0.7;              // roughly toward the hill, never straight at it
    const f: Flock = {
      x, z, alt: 0, yOff: 14 + this.rnd() * 8, h: h0, h0, turnA: 0.2 + this.rnd() * 0.45, turnW: 0.12 + this.rnd() * 0.16, turnP: this.rnd() * 6.3,
      speed: 14 + this.rnd() * 7, age: 0, bank: 0, pitch: 0, birds: [],
    };
    f.alt = this.ground(x, z) + f.yOff;
    const slots = formation(n, Math.floor(this.rnd() * FORMATIONS), this.rnd);
    for (const [lat, back, up] of slots) {
      f.birds.push({
        slot: this.free.pop()!, lat, back, up,
        ph: this.rnd() * 6.3, w: [this.rnd() * 6.3, this.rnd() * 6.3, this.rnd() * 6.3], size: 1.7 + this.rnd() * 0.5, beat: 7 + this.rnd() * 3,
      });
    }
    this.flocks.push(f);
  }

  /** Start a lone bird somewhere on the slope facing the camera (view = camera position). */
  private solo(kind: Solo['kind'], t: number, view?: T.Vector3) {
    const slot = this.free.pop(); if (slot === undefined) return;
    const vl = view ? Math.hypot(view.x, view.z) || 1 : 1, tx = view ? view.x / vl : 0, tz = view ? view.z / vl : 1;   // toward the camera
    const along = kind === 'hop' ? -20 + this.rnd() * 85 : -10 + this.rnd() * 70, across = (this.rnd() - 0.5) * 150;
    const x = tx * along - tz * across, z = tz * along + tx * across, h = this.rnd() * Math.PI * 2;
    const hop = kind === 'hop', dist = hop ? 14 + this.rnd() * 26 : 0;
    this.solos.push({
      slot, kind, t0: t, dur: hop ? dist / (8 + this.rnd() * 3) : 11,
      a: [x, this.ground(x, z) + (hop ? 4.2 : 0.5), z], dx: Math.sin(h), dz: Math.cos(h), dist, peak: 2.5 + this.rnd() * 3.5,
      size: hop ? 0.8 + this.rnd() * 0.25 : 0.9 + this.rnd() * 0.25, ph: this.rnd() * 6.3, beat: hop ? 9 + this.rnd() * 2 : 10 + this.rnd() * 2,
    });
  }

  private placeSolo(b: Solo, t: number) {
    const age = t - b.t0, k = age / b.dur;
    let x: number, y: number, z: number, vh: number, vy: number, alpha: number;
    if (b.kind === 'hop') {                                     // a low arc from one crown to another
      const land = this.ground(b.a[0] + b.dx * b.dist, b.a[2] + b.dz * b.dist) + 4.2;
      x = b.a[0] + b.dx * b.dist * k; z = b.a[2] + b.dz * b.dist * k;
      y = b.a[1] + (land - b.a[1]) * k + 4 * b.peak * k * (1 - k);
      vh = b.dist / b.dur; vy = ((land - b.a[1]) + 4 * b.peak * (1 - 2 * k)) / b.dur;
      alpha = Math.min(1, k / 0.1, (1 - k) / 0.12);
    } else {                                                    // up out of the trees, steep at first, then away
      const d = 1.5 * age + 0.45 * age * age;
      x = b.a[0] + b.dx * d; z = b.a[2] + b.dz * d;
      y = b.a[1] + 5.5 * age + 0.55 * age * age;
      vh = 1.5 + 0.9 * age; vy = 5.5 + 1.1 * age;
      alpha = Math.min(1, age / 0.6, (b.dur - age) / 1.5);
    }
    this.posA.set([x, y, z, Math.max(0, alpha)], b.slot * 4);
    this.rotA.set([Math.atan2(b.dx, b.dz), 0, clamp(Math.atan2(vy, vh), b.kind === 'hop' ? 0.45 : 0.9), b.size], b.slot * 4);
    this.flapA.set([b.ph, b.beat], b.slot * 2);
  }

  /** Advance the birds to time t (seconds). Call once per drawn frame; view = the camera position. */
  update(t: number, intensity: number, view?: T.Vector3) {
    if (t >= this.nextHop) { this.solo('hop', t, view); this.nextHop = t + 1.6 + this.rnd() * 0.4; }      // one every ~2 s
    if (t >= this.nextRise) { this.solo('rise', t, view); this.nextRise = t + 6 + this.rnd(); }           // one every ~6.5 s
    const dt = this.last < 0 ? 0 : Math.min(3, t - this.last);   // long gaps (a hidden tab) are capped
    this.last = t;
    if (t >= this.next) {
      this.spawn();
      if (this.rnd() < 0.15) this.spawn();                       // now and then two flocks at once
      this.next = t + 14 + this.rnd() * 18;                      // next one in 14–32 s
    }
    // fixed small steps, so curves, banking and altitude stay smooth however slowly frames are drawn
    const steps = Math.ceil(dt / 0.05), h = steps ? dt / steps : 0;
    for (const f of this.flocks) {
      for (let i = 0; i < steps; i++) {
        f.age += h;
        const turn = f.turnA * f.turnW * Math.cos(f.age * f.turnW + f.turnP);   // rate of a gentle meander
        f.h = f.h0 + f.turnA * Math.sin(f.age * f.turnW + f.turnP);
        f.x += Math.sin(f.h) * f.speed * h; f.z += Math.cos(f.h) * f.speed * h;
        const ahead = this.ground(f.x + Math.sin(f.h) * f.speed * 1.6, f.z + Math.cos(f.h) * f.speed * 1.6);
        const want = Math.max(this.ground(f.x, f.z), ahead) + f.yOff, climb = (want - f.alt) * Math.min(1, h * 1.2);
        f.alt += climb;
        f.bank += (clamp(-turn * 2.2, 0.45) - f.bank) * Math.min(1, h * 2);
        f.pitch += (clamp(Math.atan2(climb / h, f.speed) * 0.8, 0.3) - f.pitch) * Math.min(1, h * 2);
      }
    }
    this.posA.fill(0);
    for (const f of this.flocks) {
      const r = Math.hypot(f.x, f.z), edge = Math.min(1, f.age / 2.5) * (f.age > 5 ? 1 - smooth(185, 230, r) : 1);
      const fx = Math.sin(f.h), fz = Math.cos(f.h), rx = Math.cos(f.h), rz = -Math.sin(f.h);   // forward, right
      for (const b of f.birds) {
        const lat = b.lat + Math.sin(t * 0.55 + b.w[0]) * 1.3, back = b.back + Math.sin(t * 0.42 + b.w[1]) * 1.1;
        this.posA.set([f.x + rx * lat - fx * back, f.alt + b.up + Math.sin(t * 0.8 + b.w[2]) * 0.9, f.z + rz * lat - fz * back, Math.max(0, edge)], b.slot * 4);
        this.rotA.set([f.h + Math.sin(t * 0.7 + b.w[0]) * 0.06, f.bank + Math.sin(t * 0.9 + b.w[1]) * 0.08, f.pitch, b.size], b.slot * 4);
        this.flapA.set([b.ph, b.beat], b.slot * 2);
      }
    }
    for (const b of this.solos) this.placeSolo(b, t);
    const over = (b: Solo) => t - b.t0 >= b.dur;
    for (const b of this.solos.filter(over)) this.free.push(b.slot);
    this.solos = this.solos.filter((b) => !over(b));
    const done = (f: Flock) => (f.age > 5 && Math.hypot(f.x, f.z) > 232) || f.age > 70;
    for (const f of this.flocks.filter(done)) this.free.push(...f.birds.map((b) => b.slot));
    this.flocks = this.flocks.filter((f) => !done(f));
    for (const a of this.attrs) a.needsUpdate = true;
    for (const m of this.mats) { m.uniforms.uTime!.value = t; m.uniforms.uI!.value = intensity; }
  }
}

// Flock layouts: [sideways, behind the leader, up] per bird, in world units (birds are ~4.5 units across).
const FORMATIONS = 6;
function formation(n: number, kind: number, rnd: () => number): [number, number, number][] {
  const j = (a: number) => (rnd() - 0.5) * a;                                     // a little irregularity
  return Array.from({ length: n }, (_, i): [number, number, number] => {
    const k = Math.ceil(i / 2), s = i % 2 ? 1 : -1;
    switch (kind) {
      case 0: return [s * k * 4.2 + j(1), k * 3.2 + j(1), k * 0.25];              // V (often lopsided: one arm longer)
      case 1: return [i * 3.8 + j(1), i * 2.8 + j(1), i * 0.2];                   // echelon: one diagonal line
      case 2: return [(i - n / 2) * 4.6 + j(1.5), j(3), j(1)];                    // line abreast: side by side
      case 3: return [j(3), i * 4.8 + j(1.5), j(1.5)];                            // string: one behind another
      case 4: { const a = rnd() * 6.28, r = Math.sqrt(rnd()) * (6 + n * 0.9);     // loose cluster
        return [Math.cos(a) * r, Math.sin(a) * r, j(5)]; }
      default: { const a = i * 2.4, r = 2.6 * Math.sqrt(i + 1);                    // tight ball (sunflower spiral)
        return [Math.cos(a) * r + j(1.5), Math.sin(a) * r + j(1.5), j(4)]; }
    }
  });
}

function clamp(x: number, m: number) { return Math.max(-m, Math.min(m, x)); }
function smooth(a: number, b: number, x: number) { const k = Math.min(1, Math.max(0, (x - a) / (b - a))); return k * k * (3 - 2 * k); }
