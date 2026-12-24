// The forest behind every page, as a hologram seen from far away and 45° above, slowly circling a big
// forested hill: ~24,000 trees — lumpy shola crowns covering the slopes and the folds of the rolling land
// around it, pointed plantation conifers in rows, a broad rounded dome like the Nilgiri hills. No lit or solid models: only glowing edges and see-through fresnel faces in whitish
// gray, scan lines and a scanning band, over faint green grid lines that follow the land.
// Trees are GPU-instanced (two shapes, one draw call per layer), animated at ~30 fps, or ~15 fps when faint.
import * as T from 'three';
import { INK } from '@/lib/buckets';
import { readLevel } from '@/lib/player';
import { Flocks } from './birds';

const VERT = /* glsl */ `
  #ifdef INST
  attribute vec3 iPos; attribute vec3 iScale; attribute float iRot; attribute float iTone;
  #endif
  varying vec3 vW; varying vec3 vN; varying float vTone;
  void main() {
    vec3 p = position, n = normal; vTone = 1.0;
    #ifdef INST
    float c = cos(iRot), s = sin(iRot);
    p *= iScale; p = vec3(c * p.x + s * p.z, p.y, -s * p.x + c * p.z) + iPos;
    n /= iScale; n = vec3(c * n.x + s * n.z, n.y, -s * n.x + c * n.z);
    vTone = iTone;
    #endif
    vec4 w = modelMatrix * vec4(p, 1.0);
    vW = w.xyz; vN = normalize(mat3(modelMatrix) * n + vec3(0.0, 1e-4, 0.0));
    gl_Position = projectionMatrix * viewMatrix * w;
  }`;

// One fragment shader for every layer; RIM adds the fresnel glow on faces (lines have no normal to use).
const FRAG = /* glsl */ `
  uniform vec3 uColor; uniform float uTime, uI, uLv, uBase, uRim;
  varying vec3 vW; varying vec3 vN; varying float vTone;
  void main() {
    vec3 v = normalize(cameraPosition - vW);
    #ifdef RIM
    float fr = pow(1.0 - abs(dot(normalize(vN), v)), 2.2);
    #else
    float fr = 0.0;
    #endif
    float scan = 0.8 + 0.2 * sin(vW.y * 26.0 - uTime * 2.0);
    float sweepZ = 20.0 - mod(uTime * 9.0, 220.0);
    float band = exp(-pow((vW.z - sweepZ) * 0.3, 2.0)) * 0.35;
    float flick = 0.94 + 0.06 * sin(uTime * 19.0 + vW.x * 1.7 + vW.z * 0.9);
    float fade = 1.0 - smoothstep(140.0, 290.0, length(cameraPosition - vW));
    float a = (uBase + fr * uRim) * scan * flick * (1.0 + band * 1.6) * vTone + uLv * (uBase * 1.5 + fr * 0.15);
    gl_FragColor = vec4(uColor, a * fade * uI);
  }`;

/** One big hill in the middle (the camera circles it) on gently rolling land. Smooth and deterministic. */
const HILL = 34;
const hill = (x: number, z: number) => HILL * Math.exp(-(x * x + z * z) / (2 * 44 ** 2)) * (1 + 0.12 * Math.sin(Math.atan2(z, x) * 3));
const rolling = (x: number, z: number) => 3.6 * Math.sin(x * 0.032 + 0.6) * Math.cos(z * 0.028) + 2.4 * Math.sin(x * 0.07 + z * 0.05 + 1.3) + 1.2 * Math.cos(x * 0.15 - z * 0.12);
function height(x: number, z: number) { return hill(x, z) + rolling(x, z); }

type Shape = { pos: number[]; nrm: number[]; edges: number[] };
/** Merge parts (each moved into place) into one tree shape, ground at y = 0. */
function shape(parts: [T.BufferGeometry, [number, number, number], [number, number, number]][], trunk: number): Shape {
  const out: Shape = { pos: [], nrm: [], edges: [0, 0, 0, 0, trunk, 0] };
  const m = new T.Matrix4(), n3 = new T.Matrix3(), v = new T.Vector3(), q = new T.Quaternion();
  for (const [g0, at, sc] of parts) {
    m.compose(new T.Vector3(...at), q, new T.Vector3(...sc)); n3.getNormalMatrix(m);
    const g = g0.index ? g0.toNonIndexed() : g0.clone();
    const p = g.attributes.position as T.BufferAttribute, n = g.attributes.normal as T.BufferAttribute;
    for (let i = 0; i < p.count; i++) {
      v.fromBufferAttribute(p, i).applyMatrix4(m); out.pos.push(v.x, v.y, v.z);
      v.fromBufferAttribute(n, i).applyMatrix3(n3).normalize(); out.nrm.push(v.x, v.y, v.z);
    }
    const ed = new T.EdgesGeometry(g0, 1), ep = ed.attributes.position as T.BufferAttribute;
    for (let i = 0; i < ep.count; i++) { v.fromBufferAttribute(ep, i).applyMatrix4(m); out.edges.push(v.x, v.y, v.z); }
    g.dispose(); ed.dispose();
  }
  return out;
}

export class Forest {
  private r: T.WebGLRenderer;
  private scene = new T.Scene();
  private cam = new T.PerspectiveCamera(42, 1, 1, 600);
  private mats: T.ShaderMaterial[] = [];
  private raf = 0; private frame = 0; private clock = { t0: performance.now(), getElapsedTime: () => (performance.now() - this.clock.t0) / 1000 };
  private mx = 0; private my = 0; private px = 0; private py = 0;
  private want = 1; private shown = 1; private lv = 0;
  private birds: Flocks;

  constructor(private canvas: HTMLCanvasElement, private opts: { reduced: boolean; intensity?: number }) {
    this.r = new T.WebGLRenderer({ canvas, antialias: true, powerPreference: 'low-power' });
    this.r.setPixelRatio(Math.min(1.5, window.devicePixelRatio || 1));
    this.r.setClearColor(INK.plane);
    this.want = this.shown = opts.intensity ?? 1;

    const ico = new T.IcosahedronGeometry(1, 0), cone = new T.ConeGeometry(1, 1, 6, 1);
    const shapes = {
      // shola: a short trunk under a lumpy crown of three blobs
      shola: shape([[ico, [0, 1.5, 0], [0.95, 0.7, 0.95]], [ico, [0.6, 1.3, 0.25], [0.65, 0.5, 0.65]], [ico, [-0.5, 1.35, -0.4], [0.6, 0.48, 0.6]]], 0.9),
      // plantation conifer (pine, cypress): three narrowing tiers on a bare stem
      conifer: shape([[cone, [0, 1.25, 0], [0.62, 1.2, 0.62]], [cone, [0, 1.95, 0], [0.46, 1.05, 0.46]], [cone, [0, 2.6, 0], [0.3, 0.9, 0.3]]], 0.7),
    };
    ico.dispose(); cone.dispose();

    let seed = 11;
    const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    const lists = { shola: [] as number[][], conifer: [] as number[][] };
    // tone: trees glow a little brighter the higher they stand, so the hill reads as a lit dome
    const plant = (kind: keyof typeof lists, x: number, z: number, s: number, tone = 1) =>
      lists[kind].push([x, height(x, z), z, s * (0.85 + rnd() * 0.3), s * (0.8 + rnd() * 0.45), s * (0.85 + rnd() * 0.3), rnd() * 6.3, tone * (0.75 + rnd() * 0.5)]);

    // shola–grassland mosaic: thick forest where the land folds down, thinner on the ridges
    // the hill's slopes are thick with forest, its top is open grass; around it, forest is thickest in the folds
    const X = 165, Z0 = X, Z1 = -X;
    for (let tries = 0, placed = 0; placed < 18000 && tries < 120000; tries++) {
      const x = (rnd() - 0.5) * 2 * X, z = Z1 + rnd() * (Z0 - Z1);
      if (x * x + z * z > X * X) continue;
      const up = hill(x, z) / HILL, valley = 1 - Math.min(1, Math.max(0, (rolling(x, z) + 3) / 8));
      const keep = up > 0.12 ? 0.98 : 0.45 + valley * 0.55;
      if (rnd() > keep) continue;
      plant(rnd() < 0.12 ? 'conifer' : 'shola', x, z, 1.1 + Math.max(valley, up) * 0.5, 0.75 + up * 0.7);
      placed++;
    }
    // extra trees on the hill itself so its slopes read as one continuous canopy
    for (let k = 0; k < 5000; k++) {
      const a = rnd() * 6.3, r = Math.sqrt(rnd()) * 85, x = Math.cos(a) * r, z = Math.sin(a) * r, up = hill(x, z) / HILL;
      plant(rnd() < 0.1 ? 'conifer' : 'shola', x, z, 1.2 + up * 0.3, 0.8 + up * 0.8);
    }
    // eucalyptus / pine plantations, planted in rows
    for (let k = 0; k < 16; k++) {
      const ang = rnd() * 6.3, rad = 55 + rnd() * 90, cx = Math.cos(ang) * rad, cz = Math.sin(ang) * rad, a = rnd() * Math.PI, ca = Math.cos(a), sa = Math.sin(a);
      const w = 4 + Math.floor(rnd() * 5), d = 3 + Math.floor(rnd() * 4);
      for (let i = -w; i <= w; i++) for (let j = -d; j <= d; j++) if (rnd() > 0.12) plant('conifer', cx + (i * ca - j * sa) * 2.1, cz + (i * sa + j * ca) * 2.1, 1.15);
    }

    const holo = new T.Color(INK.holo), green = new T.Color(INK.brand700);
    const mat = (rim: boolean, inst: boolean, color: T.Color, base: number, rimK: number) => {
      const defines: Record<string, string> = {};
      if (rim) defines.RIM = '';
      if (inst) defines.INST = '';
      const s = new T.ShaderMaterial({
        defines, uniforms: { uColor: { value: color }, uTime: { value: 0 }, uI: { value: this.shown }, uLv: { value: 0 }, uBase: { value: base }, uRim: { value: rimK } },
        vertexShader: VERT, fragmentShader: FRAG, transparent: true, depthWrite: false, blending: T.AdditiveBlending, side: T.DoubleSide,
      });
      this.mats.push(s); return s;
    };
    const instanced = (pos: number[], nrm: number[] | null, list: number[][]) => {
      const g = new T.InstancedBufferGeometry();
      g.setAttribute('position', new T.Float32BufferAttribute(pos, 3));
      g.setAttribute('normal', new T.Float32BufferAttribute(nrm ?? new Array<number>(pos.length).fill(0), 3));
      const col = (from: number, n: number) => new T.InstancedBufferAttribute(new Float32Array(list.flatMap((r) => r.slice(from, from + n))), n);
      g.setAttribute('iPos', col(0, 3)); g.setAttribute('iScale', col(3, 3)); g.setAttribute('iRot', col(6, 1)); g.setAttribute('iTone', col(7, 1));
      g.instanceCount = list.length;
      return g;
    };
    for (const kind of ['shola', 'conifer'] as const) {
      const s = shapes[kind], list = lists[kind];
      const faces = new T.Mesh(instanced(s.pos, s.nrm, list), mat(true, true, holo, 0.03, 0.22));
      const lines = new T.LineSegments(instanced(s.edges, null, list), mat(false, true, holo, kind === 'conifer' ? 0.42 : 0.34, 0));
      faces.frustumCulled = lines.frustumCulled = false;
      // the faint crowns hide what stands behind them (as real canopy does), so edges never pile up into white;
      // pushed back a little so each crown's own outline still shows
      Object.assign(faces.material, { depthWrite: true, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
      faces.renderOrder = 0; lines.renderOrder = 1;
      this.scene.add(faces, lines);
    }

    // the ground, invisible: it only writes depth, so the hill hides what stands behind it (no blown-out far slope)
    const land = new T.PlaneGeometry(2 * X, 2 * X, 150, 150).rotateX(-Math.PI / 2), lp = land.attributes.position as T.BufferAttribute;
    for (let i = 0; i < lp.count; i++) lp.setY(i, height(lp.getX(i), lp.getZ(i)));
    const ground = new T.Mesh(land, new T.MeshBasicMaterial({ colorWrite: false, polygonOffset: true, polygonOffsetFactor: 2, polygonOffsetUnits: 2 }));
    ground.renderOrder = -1;
    this.scene.add(ground);

    // the land itself: faint green grid lines that follow the hills
    const grid: number[] = [], step = 6, seg = 3;
    for (let z = Z0; z >= Z1; z -= step) for (let x = -X; x < X; x += seg) grid.push(x, height(x, z), z, x + seg, height(x + seg, z), z);
    for (let x = -X; x <= X; x += step) for (let z = Z0; z > Z1; z -= seg) grid.push(x, height(x, z), z, x, height(x, z - seg), z - seg);
    // contour rings around the hill every 8 units of height, found by bisection along each bearing
    const rings: number[] = [];
    for (let h = 6; h < HILL; h += 6) {
      const at = (a: number) => {
        let lo = 0, hi = 120;
        for (let i = 0; i < 24; i++) { const mid = (lo + hi) / 2; if (height(Math.cos(a) * mid, Math.sin(a) * mid) > h) lo = mid; else hi = mid; }
        return [Math.cos(a) * lo, h + 0.3, Math.sin(a) * lo];
      };
      for (let k = 0; k < 160; k++) rings.push(...at((k / 160) * Math.PI * 2), ...at(((k + 1) / 160) * Math.PI * 2));
    }
    const gg = new T.BufferGeometry();
    gg.setAttribute('position', new T.Float32BufferAttribute(grid, 3)); gg.setAttribute('normal', new T.Float32BufferAttribute(new Array<number>(grid.length).fill(0), 3));
    this.scene.add(new T.LineSegments(gg, mat(false, false, green, 0.07, 0)));
    const rg = new T.BufferGeometry();
    rg.setAttribute('position', new T.Float32BufferAttribute(rings, 3)); rg.setAttribute('normal', new T.Float32BufferAttribute(new Array<number>(rings.length).fill(0), 3));
    const ringMat = mat(false, false, green, 0.22, 0); ringMat.depthTest = false; // rings show through the canopy, like a map overlay
    const ringLines = new T.LineSegments(rg, ringMat); ringLines.renderOrder = 2;
    this.scene.add(ringLines);

    // flocks of hologram birds crossing at random times (disposed with the scene)
    this.birds = new Flocks(holo.clone().lerp(green, 0.65), INK.plane, height);   // green outline over a dark silhouette; truly random timing
    this.scene.add(this.birds.object);

    window.addEventListener('pointermove', this.pointer);
    window.addEventListener('resize', this.resize);
    window.addEventListener('scroll', this.still, { passive: true });
    document.addEventListener('visibilitychange', this.kick);
    this.resize();
    this.kick();
  }

  /** 1 = full hologram (the hero), lower = quieter behind content. Eases there over ~1 s. */
  setIntensity(k: number) { this.want = k; this.still(); }

  private pointer = (e: PointerEvent) => { this.mx = e.clientX / window.innerWidth - 0.5; this.my = e.clientY / window.innerHeight - 0.5; };
  private resize = () => {
    this.r.setSize(window.innerWidth, window.innerHeight, false);
    this.cam.aspect = window.innerWidth / window.innerHeight;
    this.cam.updateProjectionMatrix();
    this.still();
  };
  /** When not animating (reduced motion, hidden tab): redraw one settled frame after a change. */
  private still = () => { if (this.opts.reduced || !this.raf) { this.shown = this.target(); this.draw(4, 0); } };
  // below the hero it fades to the quiet level of the other pages, so text stays readable over it
  private target() { return this.want * (1 - (this.want > 0.5 ? 0.8 : 0.5) * Math.min(1, window.scrollY / 700)); }
  private kick = () => {
    if (!document.hidden && !this.opts.reduced && !this.raf) this.raf = requestAnimationFrame(this.loop);
    if (document.hidden) { cancelAnimationFrame(this.raf); this.raf = 0; }
    if (this.opts.reduced) this.still();
  };
  private loop = () => {
    this.raf = requestAnimationFrame(this.loop);
    // ~30 fps as the hero; half of that where it is only a faint backdrop, which leaves the graphics card to the page
    if (this.frame++ % (this.shown < 0.35 ? 4 : 2)) return;
    this.shown += (this.target() - this.shown) * 0.06;
    this.lv += (readLevel().level - this.lv) * 0.3;
    const t = this.clock.getElapsedTime();
    this.birds.update(t, this.shown, this.cam.position);   // birds only fly while animating (none under reduced motion)
    this.draw(t, this.lv);
  };

  private draw(t: number, lv: number) {
    this.px += (this.mx - this.px) * 0.04; this.py += (this.my - this.py) * 0.04;
    const scroll = Math.min(1, window.scrollY / 1600);
    // far away and 45° above, circling the hill once every ~4 minutes; the pointer nudges the angle a little
    const az = 0.9 + t * 0.026 + this.px * 0.25, R = 150 - scroll * 15, up = 0.785 - this.py * 0.06 - scroll * 0.1;
    this.cam.position.set(Math.cos(az) * R * Math.cos(up), 14 + R * Math.sin(up), Math.sin(az) * R * Math.cos(up));
    this.cam.lookAt(0, 14, 0);
    for (const mm of this.mats) { mm.uniforms.uTime!.value = t; mm.uniforms.uI!.value = this.shown; mm.uniforms.uLv!.value = lv; }
    this.r.render(this.scene, this.cam);
  }

  dispose() {
    cancelAnimationFrame(this.raf);
    window.removeEventListener('pointermove', this.pointer);
    window.removeEventListener('resize', this.resize);
    window.removeEventListener('scroll', this.still);
    document.removeEventListener('visibilitychange', this.kick);
    this.scene.traverse((x) => {
      if (!(x instanceof T.Mesh || x instanceof T.LineSegments)) return;
      x.geometry.dispose(); (Array.isArray(x.material) ? x.material : [x.material]).forEach((mm: T.Material) => mm.dispose());
    });
    this.r.dispose();
  }
}
