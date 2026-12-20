// The crystal forest behind every page, drawn as a hologram: no lit or solid models, only glowing edges,
// see-through fresnel faces and scan lines in whitish gray, reflected in a mirror-black floor over a faint green grid.
// Cheap on purpose (one draw call per layer, ~30 fps). It brightens with the live sound and dims away from the hero.
import * as T from 'three';
import { INK } from '@/lib/buckets';
import { readLevel } from '@/lib/player';

const VERT = /* glsl */ `
  varying vec3 vW; varying vec3 vN;
  void main() {
    vec4 w = modelMatrix * vec4(position, 1.0);
    vW = w.xyz; vN = normalize(mat3(modelMatrix) * normal);
    gl_Position = projectionMatrix * viewMatrix * w;
  }`;

// One fragment shader for faces, edges and the reflection; LINES skips the fresnel term.
const FRAG = (lines: boolean) => /* glsl */ `
  uniform vec3 uColor; uniform float uTime, uI, uLv, uBase, uRim, uRefl;
  varying vec3 vW; varying vec3 vN;
  void main() {
    vec3 v = normalize(cameraPosition - vW);
    float y = abs(vW.y);
    float fr = ${lines ? '0.0' : 'pow(1.0 - abs(dot(normalize(vN), v)), 2.4)'};
    float scan = 0.72 + 0.28 * sin(y * 34.0 - uTime * 2.2);
    float sweepY = mod(uTime * 0.9, 16.0) - 2.0;
    float band = exp(-pow((y - sweepY) * 1.4, 2.0));
    float flick = 0.93 + 0.07 * sin(uTime * 21.0 + vW.x * 2.7 + vW.z);
    float fade = 1.0 - smoothstep(16.0, 66.0, length(cameraPosition - vW));
    float a = (uBase + fr * uRim) * scan * flick + band * (uBase + 0.05) * 1.6 + uLv * (0.05 + fr * 0.25);
    a *= fade * uI;
    if (uRefl > 0.0) a *= uRefl * exp(vW.y * 0.55);
    gl_FragColor = vec4(uColor, a);
  }`;

const GRID_FRAG = /* glsl */ `
  uniform vec3 uColor; uniform float uTime, uI, uLv;
  varying vec3 vW; varying vec3 vN;
  void main() {
    float d = length(cameraPosition.xz - vW.xz);
    float fade = 1.0 - smoothstep(6.0, 58.0, d);
    float ring = exp(-pow(d - mod(uTime * 6.0, 70.0), 2.0) * 0.08);
    gl_FragColor = vec4(uColor, (0.13 + ring * (0.12 + uLv * 0.5)) * fade * uI);
  }`;

type Uniforms = { uColor: { value: T.Color }; uTime: { value: number }; uI: { value: number }; uLv: { value: number }; uBase: { value: number }; uRim: { value: number }; uRefl: { value: number } };

export class Forest {
  private r: T.WebGLRenderer;
  private scene = new T.Scene();
  private cam = new T.PerspectiveCamera(50, 1, 0.1, 200);
  private mats: T.ShaderMaterial[] = [];
  private motes: T.Points; private moteBase: Float32Array; private motePhase: Float32Array;
  private raf = 0; private frame = 0; private clock = { t0: performance.now(), getElapsedTime: () => (performance.now() - this.clock.t0) / 1000 };
  private mx = 0; private my = 0; private px = 0; private py = 0;
  private want = 1; private shown = 1; private lv = 0;

  constructor(private canvas: HTMLCanvasElement, private opts: { reduced: boolean; intensity?: number }) {
    this.r = new T.WebGLRenderer({ canvas, antialias: true, powerPreference: 'low-power' });
    this.r.setPixelRatio(Math.min(1.5, window.devicePixelRatio || 1));
    this.r.setClearColor(INK.plane);
    this.want = this.shown = opts.intensity ?? 1;

    let seed = 11;
    const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    const faces: number[] = [], normals: number[] = [], edges: number[] = [];
    const m = new T.Matrix4(), q = new T.Quaternion(), e = new T.Euler(), p = new T.Vector3(), sc = new T.Vector3();
    const add = (g: T.BufferGeometry, pos: [number, number, number], scale: [number, number, number], rot: [number, number, number] = [0, 0, 0]) => {
      m.compose(p.set(...pos), q.setFromEuler(e.set(...rot)), sc.set(...scale));
      // copy first: toNonIndexed() returns the shared shape itself when it is already non-indexed
      const f = (g.index ? g.toNonIndexed() : g.clone()).applyMatrix4(m); f.computeVertexNormals();
      faces.push(...(f.attributes.position!.array as Float32Array)); normals.push(...(f.attributes.normal!.array as Float32Array));
      const ed = new T.EdgesGeometry(g, 1).applyMatrix4(m);
      edges.push(...(ed.attributes.position!.array as Float32Array));
      f.dispose(); ed.dispose();
    };
    const prism = new T.CylinderGeometry(1, 1, 1, 5, 1), oct = new T.OctahedronGeometry(1, 0), ico = new T.IcosahedronGeometry(1, 0);

    // stunted shola crowns (crystal clusters), tall spires and ground shards; a clearing down the middle
    for (let n = 0; n < 150;) {
      const x = (rnd() - 0.5) * 96, z = -5 - rnd() * 50;
      if (Math.abs(x) < 4 + (z > -16 ? 3 : 0) && z > -28) continue;
      const th = 0.9 + rnd() * 1.7;
      add(prism, [x, th / 2, z], [0.07, th, 0.07], [0, rnd() * 3, 0]);
      if (rnd() < 0.35) {
        for (let k = 0, s = 1.1 + rnd() * 0.8, y = th; k < 3; k++, y += s * 1.1, s *= 0.72) add(oct, [x, y + s, z], [s, s * 1.6, s], [0, rnd() * 3, 0]);
      } else {
        const cs = 1 + rnd() * 1.5;
        for (let k = 0; k < 3 + Math.floor(rnd() * 3); k++) {
          add(ico, [x + (rnd() - 0.5) * cs * 1.3, th + cs * (0.5 + rnd() * 0.7), z + (rnd() - 0.5) * cs], [cs * (0.6 + rnd() * 0.5), cs * (0.55 + rnd() * 0.45), cs * (0.6 + rnd() * 0.5)], [rnd() * 3, rnd() * 3, rnd() * 3]);
        }
      }
      n++;
    }
    for (let n = 0; n < 60; n++) {
      const x = (rnd() - 0.5) * 40, z = -2 - rnd() * 26, h = 0.3 + rnd() * 0.9;
      if (Math.abs(x) < 2.5) continue;
      add(oct, [x, h * 0.7, z], [h * 0.28, h, h * 0.28], [(rnd() - 0.5) * 0.7, rnd() * 3, (rnd() - 0.5) * 0.7]);
    }
    prism.dispose(); oct.dispose(); ico.dispose();

    const holo = new T.Color(INK.holo), green = new T.Color(INK.brand700);
    const mat = (lines: boolean, base: number, rim: number, refl: number) => {
      const u: Uniforms = { uColor: { value: holo }, uTime: { value: 0 }, uI: { value: this.shown }, uLv: { value: 0 }, uBase: { value: base }, uRim: { value: rim }, uRefl: { value: refl } };
      const s = new T.ShaderMaterial({ uniforms: u, vertexShader: VERT, fragmentShader: FRAG(lines), transparent: true, depthWrite: false, blending: T.AdditiveBlending, side: T.DoubleSide });
      this.mats.push(s); return s;
    };
    const fg = new T.BufferGeometry();
    fg.setAttribute('position', new T.Float32BufferAttribute(faces, 3)); fg.setAttribute('normal', new T.Float32BufferAttribute(normals, 3));
    const eg = new T.BufferGeometry();
    eg.setAttribute('position', new T.Float32BufferAttribute(edges, 3)); eg.setAttribute('normal', new T.Float32BufferAttribute(new Float32Array(edges.length), 3));
    // the forest, then the same forest upside down: its reflection in the black mirror floor
    for (const refl of [0, 0.32]) {
      const g = new T.Group();
      g.add(new T.Mesh(fg, mat(false, 0.01, 0.12, refl)), new T.LineSegments(eg, mat(true, 0.34, 0, refl)));
      if (refl) g.scale.y = -1;
      this.scene.add(g);
    }

    const grid: number[] = [];
    for (let i = -60; i <= 60; i += 2) grid.push(i, 0.001, 8, i, 0.001, -70);
    for (let z = 8; z >= -70; z -= 2) grid.push(-60, 0.001, z, 60, 0.001, z);
    const gg = new T.BufferGeometry();
    gg.setAttribute('position', new T.Float32BufferAttribute(grid, 3)); gg.setAttribute('normal', new T.Float32BufferAttribute(new Float32Array(grid.length), 3));
    const gm = new T.ShaderMaterial({ uniforms: { uColor: { value: green }, uTime: { value: 0 }, uI: { value: this.shown }, uLv: { value: 0 } }, vertexShader: VERT, fragmentShader: GRID_FRAG, transparent: true, depthWrite: false, blending: T.AdditiveBlending });
    this.mats.push(gm);
    this.scene.add(new T.LineSegments(gg, gm));

    // light motes drifting up through the trees; they turn green while a call plays
    const dot = document.createElement('canvas'); dot.width = dot.height = 32;
    const c2 = dot.getContext('2d')!; const grad = c2.createRadialGradient(16, 16, 0, 16, 16, 16);
    grad.addColorStop(0, '#fff'); grad.addColorStop(1, 'rgba(255,255,255,0)'); c2.fillStyle = grad; c2.fillRect(0, 0, 32, 32);
    const M = 160, mp = new Float32Array(M * 3), mc = new Float32Array(M * 3);
    this.motePhase = new Float32Array(M);
    for (let i = 0; i < M; i++) { mp.set([(rnd() - 0.5) * 34, rnd() * 6, -1 - rnd() * 24], i * 3); this.motePhase[i] = rnd() * 50; }
    this.moteBase = mp.slice();
    const pg = new T.BufferGeometry();
    pg.setAttribute('position', new T.BufferAttribute(mp, 3)); pg.setAttribute('color', new T.BufferAttribute(mc, 3));
    this.motes = new T.Points(pg, new T.PointsMaterial({ size: 0.11, vertexColors: true, map: new T.CanvasTexture(dot), transparent: true, blending: T.AdditiveBlending, depthWrite: false }));
    this.scene.add(this.motes);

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
  /** Under reduced motion nothing animates: redraw one settled frame when something changes. */
  private still = () => { if (this.opts.reduced) { this.shown = this.target(); this.draw(4, 0); } };
  private target() { return this.want * (1 - 0.5 * Math.min(1, window.scrollY / 900)); }
  private kick = () => {
    if (!document.hidden && !this.opts.reduced && !this.raf) this.raf = requestAnimationFrame(this.loop);
    if (document.hidden) { cancelAnimationFrame(this.raf); this.raf = 0; }
    if (this.opts.reduced) this.still();
  };
  private loop = () => {
    this.raf = requestAnimationFrame(this.loop);
    if (this.frame++ % 2) return;
    this.shown += (this.target() - this.shown) * 0.06;
    this.lv += (readLevel().level - this.lv) * 0.3;
    this.draw(this.clock.getElapsedTime(), this.lv);
  };

  private draw(t: number, lv: number) {
    this.px += (this.mx - this.px) * 0.04; this.py += (this.my - this.py) * 0.04;
    const scroll = Math.min(1, window.scrollY / 1600);
    this.cam.position.set(this.px * 1.2 + Math.sin(t * 0.05) * 0.5, 1.6 - this.py * 0.5 + scroll * 1.2, 7 - scroll * 2);
    this.cam.lookAt(this.px * 0.6, 2.1 + scroll * 0.4, -12);
    for (const m of this.mats) { m.uniforms.uTime!.value = t; m.uniforms.uI!.value = this.shown; m.uniforms.uLv!.value = lv; }

    const pos = this.motes.geometry.attributes.position as T.BufferAttribute, col = this.motes.geometry.attributes.color as T.BufferAttribute;
    const holo = new T.Color(INK.holo), green = new T.Color(INK.brand700), c = new T.Color();
    for (let i = 0; i < pos.count; i++) {
      const ph = this.motePhase[i]!;
      const y = (this.moteBase[i * 3 + 1]! + t * (0.12 + (ph % 1) * 0.1)) % 6;
      pos.setXYZ(i, this.moteBase[i * 3]! + Math.sin(t * 0.3 + ph) * 0.6, y, this.moteBase[i * 3 + 2]! + Math.cos(t * 0.25 + ph) * 0.6);
      const b = (0.25 + 0.75 * Math.max(0, Math.sin(t * (0.5 + (ph % 1)) + ph)) ** 3) * Math.sin((y / 6) * Math.PI) * this.shown * (0.7 + lv * 1.5);
      c.copy(holo).lerp(green, Math.min(1, lv * 1.6)).multiplyScalar(b);
      col.setXYZ(i, c.r, c.g, c.b);
    }
    pos.needsUpdate = col.needsUpdate = true;
    this.r.render(this.scene, this.cam);
  }

  dispose() {
    cancelAnimationFrame(this.raf);
    window.removeEventListener('pointermove', this.pointer);
    window.removeEventListener('resize', this.resize);
    window.removeEventListener('scroll', this.still);
    document.removeEventListener('visibilitychange', this.kick);
    const seen = new Set<object>();
    this.scene.traverse((x) => {
      if (!(x instanceof T.Mesh || x instanceof T.Points || x instanceof T.LineSegments)) return;
      for (const r of [x.geometry, ...(Array.isArray(x.material) ? x.material : [x.material])] as { dispose: () => void }[]) if (!seen.has(r)) { seen.add(r); r.dispose(); }
    });
    this.r.dispose();
  }
}
