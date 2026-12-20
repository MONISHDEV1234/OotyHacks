// Hologram flocks over the forest: every few seconds (random) a flock of 7–16 birds enters from a random
// direction, flies across in a loose V just above the canopy (following the land) with flapping wings, and leaves. Birds are glowing line
// drawings (body + jointed wings), GPU-instanced from a fixed pool; the wing beat is computed in the shader.
import * as T from 'three';

const POOL = 72;

const VERT = /* glsl */ `
  attribute vec3 iPos; attribute float iHead, iPhase, iAlpha;
  uniform float uTime;
  varying float vA; varying vec3 vW;
  void main() {
    vec3 p = position;
    float beat = sin(uTime * 7.0 + iPhase);
    p.y += beat * 0.55 * abs(p.x) - 0.12 * abs(p.x) * abs(p.x);   // wings flap, tips droop a little
    p.z += abs(p.x) * 0.08 * beat;
    p *= 2.1;
    float c = cos(iHead), s = sin(iHead);
    p = vec3(c * p.x + s * p.z, p.y, -s * p.x + c * p.z) + iPos;
    vec4 w = modelMatrix * vec4(p, 1.0);
    vW = w.xyz; vA = iAlpha;
    gl_Position = projectionMatrix * viewMatrix * w;
  }`;

const FRAG = /* glsl */ `
  uniform vec3 uColor; uniform float uI;
  varying float vA; varying vec3 vW;
  void main() {
    float fade = 1.0 - smoothstep(220.0, 340.0, length(cameraPosition - vW));
    gl_FragColor = vec4(uColor, 0.85 * vA * fade * uI);
  }`;

// one bird, nose along +z: body, then each wing as two segments (shoulder → elbow → tip)
const SHAPE = [0, 0, -0.55, 0, 0, 0.7,
  0, 0, 0.12, -0.7, 0, -0.05, -0.7, 0, -0.05, -1.45, 0, -0.45,
  0, 0, 0.12, 0.7, 0, -0.05, 0.7, 0, -0.05, 1.45, 0, -0.45];

type Bird = { slot: number; dx: number; dz: number; dy: number; ph: number; bob: number };
type Flock = { x: number; z: number; y: number; head: number; vx: number; vz: number; birds: Bird[]; t0: number; life: number };

export class Flocks {
  private geo = new T.InstancedBufferGeometry();
  private mat: T.ShaderMaterial;
  private pos = new Float32Array(POOL * 3); private head = new Float32Array(POOL); private phase = new Float32Array(POOL); private alpha = new Float32Array(POOL);
  private free = Array.from({ length: POOL }, (_, i) => i);
  private flocks: Flock[] = [];
  private next = 2.5;
  readonly object: T.LineSegments;

  constructor(color: T.Color, private ground: (x: number, z: number) => number, private rnd: () => number = Math.random) {
    this.geo.setAttribute('position', new T.Float32BufferAttribute(SHAPE, 3));
    const dyn = (a: Float32Array, n: number) => { const b = new T.InstancedBufferAttribute(a, n); b.setUsage(T.DynamicDrawUsage); return b; };
    this.geo.setAttribute('iPos', dyn(this.pos, 3)); this.geo.setAttribute('iHead', dyn(this.head, 1));
    this.geo.setAttribute('iPhase', dyn(this.phase, 1)); this.geo.setAttribute('iAlpha', dyn(this.alpha, 1));
    this.geo.instanceCount = POOL;
    this.mat = new T.ShaderMaterial({ uniforms: { uColor: { value: color }, uTime: { value: 0 }, uI: { value: 1 } }, vertexShader: VERT, fragmentShader: FRAG, transparent: true, depthWrite: false, blending: T.AdditiveBlending });
    this.object = new T.LineSegments(this.geo, this.mat);
    this.object.frustumCulled = false;
    this.object.renderOrder = 3;
  }

  private spawn(t: number) {
    const n = 7 + Math.floor(this.rnd() * 10);
    if (this.free.length < n) return;
    const dir = this.rnd() * Math.PI * 2, side = (this.rnd() - 0.5) * 120, speed = 15 + this.rnd() * 8;
    const ux = Math.cos(dir), uz = Math.sin(dir);                       // travel direction
    const start = 200;                                                   // enter far outside, cross, leave far outside
    const f: Flock = {
      x: -ux * start - uz * side, z: -uz * start + ux * side, y: 12 + this.rnd() * 8,   // height above the canopy
      head: Math.atan2(ux, uz), vx: ux * speed, vz: uz * speed, birds: [], t0: t, life: (2 * start) / speed,
    };
    const v = this.rnd() < 0.65;                                         // a V, or a loose wheeling group
    for (let i = 0; i < n; i++) {
      const k = Math.ceil(i / 2), s = i % 2 ? 1 : -1;
      const back = v ? k * 3.4 : (this.rnd() - 0.5) * 22, lat = v ? s * k * 2.9 : (this.rnd() - 0.5) * 22;
      f.birds.push({
        slot: this.free.pop()!, dx: -ux * back - uz * lat + (this.rnd() - 0.5) * 1.5, dz: -uz * back + ux * lat + (this.rnd() - 0.5) * 1.5,
        dy: (this.rnd() - 0.5) * 3, ph: this.rnd() * 6.3, bob: this.rnd() * 6.3,
      });
    }
    this.flocks.push(f);
  }

  /** Advance the flocks to time t (seconds). Call once per drawn frame. */
  update(t: number, intensity: number) {
    if (t >= this.next) {
      this.spawn(t);
      if (this.rnd() < 0.25) this.spawn(t);                               // sometimes two flocks at once
      this.next = t + 4 + this.rnd() * 10;                                 // next one in 4–14 s
    }
    this.alpha.fill(0);
    for (const f of this.flocks) {
      // positions follow real elapsed time, so flocks keep their speed however slowly frames are drawn
      const age = t - f.t0, k = age / f.life, edge = Math.min(1, k * 6, (1 - k) * 6);  // fade in on arrival, out on leaving
      const fx = f.x + f.vx * age, fz = f.z + f.vz * age;
      // skim the forest: follow the land (looking a little ahead so they rise before the hill, not into it)
      const fy = Math.max(this.ground(fx, fz), this.ground(fx + f.vx * 1.5, fz + f.vz * 1.5)) + 4 + f.y;
      for (const b of f.birds) {
        this.pos.set([fx + b.dx + Math.sin(t * 0.7 + b.bob) * 0.8, fy + b.dy + Math.sin(t * 1.3 + b.bob) * 0.9, fz + b.dz], b.slot * 3);
        this.head[b.slot] = f.head; this.phase[b.slot] = b.ph; this.alpha[b.slot] = Math.max(0, edge);
      }
    }
    const done = (x: Flock) => t - x.t0 >= x.life;
    for (const f of this.flocks.filter(done)) this.free.push(...f.birds.map((b) => b.slot));
    this.flocks = this.flocks.filter((x) => !done(x));
    for (const name of ['iPos', 'iHead', 'iPhase', 'iAlpha']) (this.geo.attributes[name] as T.InstancedBufferAttribute).needsUpdate = true;
    this.mat.uniforms.uTime!.value = t; this.mat.uniforms.uI!.value = intensity;
  }

}
