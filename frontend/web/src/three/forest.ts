// The night forest behind every page: stunted shola trees, far grassland hills, a moon, stars and fireflies.
// Cheap on purpose (no antialias, 1x pixels, ~30 fps); fireflies brighten while anything is playing.
import * as T from 'three';
import { readLevel } from '@/lib/player';

export class Forest {
  private r: T.WebGLRenderer;
  private scene = new T.Scene();
  private cam = new T.PerspectiveCamera(50, 1, 0.1, 200);
  private flies: T.Points; private flyBase: Float32Array; private flyPhase: Float32Array;
  private raf = 0; private frame = 0; private clock = { t0: performance.now(), getElapsedTime: () => (performance.now() - this.clock.t0) / 1000 };
  private mx = 0; private my = 0; private px = 0; private py = 0;

  constructor(private canvas: HTMLCanvasElement, private opts: { reduced: boolean }) {
    this.r = new T.WebGLRenderer({ canvas, antialias: false, powerPreference: 'low-power' });
    this.r.setPixelRatio(1);
    this.r.setClearColor('#04070a');
    const s = this.scene;
    s.fog = new T.Fog('#04070a', 6, 60);
    s.add(new T.HemisphereLight('#6f86a8', '#0a120c', 0.7));
    const moonLight = new T.DirectionalLight('#cfdcff', 0.9);
    moonLight.position.set(20, 18, -40);
    s.add(moonLight);

    const ground = new T.Mesh(new T.PlaneGeometry(300, 300), new T.MeshLambertMaterial({ color: '#070c09' }));
    ground.rotation.x = -Math.PI / 2;
    s.add(ground);

    const hillM = new T.MeshLambertMaterial({ color: '#0b140f', flatShading: true });
    for (let i = 0; i < 9; i++) {
      const h = new T.Mesh(new T.IcosahedronGeometry(1, 1), hillM);
      h.position.set(-70 + i * 18 + Math.sin(i * 3) * 6, -2, -62 - (i % 3) * 8);
      h.scale.set(16 + (i % 4) * 5, 7 + (i % 3) * 3.5, 12);
      s.add(h);
    }

    const N = 280;
    const crown = new T.InstancedMesh(new T.IcosahedronGeometry(1, 0), new T.MeshLambertMaterial({ flatShading: true }), N);
    const trunk = new T.InstancedMesh(new T.CylinderGeometry(0.12, 0.2, 1, 5), new T.MeshLambertMaterial({ color: '#0a0d0b' }), N);
    const d = new T.Object3D(), c = new T.Color();
    let n = 0, seed = 7;
    const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    while (n < N) {
      const x = (rnd() - 0.5) * 100, z = -4 - rnd() * 52;
      if (Math.abs(x) < 3.5 + (z > -14 ? 3 : 0) && z > -26) continue;
      const th = 0.8 + rnd() * 1.6, cs = 1 + rnd() * 1.8;
      d.position.set(x, th / 2, z); d.scale.set(1, th, 1); d.rotation.set(0, 0, 0); d.updateMatrix(); trunk.setMatrixAt(n, d.matrix);
      d.position.set(x, th + cs * 0.6, z); d.scale.set(cs * 1.2, cs * (0.8 + rnd() * 0.4), cs * 1.1); d.rotation.set(rnd(), rnd() * 3, 0); d.updateMatrix(); crown.setMatrixAt(n, d.matrix);
      crown.setColorAt(n, c.setHSL(0.36 + rnd() * 0.08, 0.3, 0.05 + rnd() * 0.05));
      n++;
    }
    s.add(crown, trunk);

    const moon = new T.Mesh(new T.IcosahedronGeometry(2.2, 2), new T.MeshBasicMaterial({ color: '#e8edf2', fog: false }));
    moon.position.set(42, 34, -95);
    s.add(moon);

    const dot = document.createElement('canvas'); dot.width = dot.height = 32;
    const g = dot.getContext('2d')!; g.fillStyle = '#fff'; g.beginPath(); g.arc(16, 16, 14, 0, Math.PI * 2); g.fill();
    const tex = new T.CanvasTexture(dot);

    const stars = new T.BufferGeometry(), sp: number[] = [];
    for (let i = 0; i < 600; i++) { const a = rnd() * Math.PI * 2, e = 0.12 + rnd() * 1.2; sp.push(Math.cos(a) * Math.cos(e) * 120, 8 + Math.sin(e) * 90, -Math.abs(Math.sin(a)) * Math.cos(e) * 120 - 20); }
    stars.setAttribute('position', new T.Float32BufferAttribute(sp, 3));
    s.add(new T.Points(stars, new T.PointsMaterial({ color: '#c9d3df', size: 1.6, sizeAttenuation: false, map: tex, alphaTest: 0.5, fog: false })));

    const F = 150, fp = new Float32Array(F * 3), fc = new Float32Array(F * 3);
    this.flyPhase = new Float32Array(F);
    for (let i = 0; i < F; i++) { fp.set([(rnd() - 0.5) * 30, 0.3 + rnd() * 4, -1 - rnd() * 22], i * 3); this.flyPhase[i] = rnd() * 50; }
    this.flyBase = fp.slice();
    const fg = new T.BufferGeometry();
    fg.setAttribute('position', new T.BufferAttribute(fp, 3));
    fg.setAttribute('color', new T.BufferAttribute(fc, 3));
    this.flies = new T.Points(fg, new T.PointsMaterial({ size: 0.13, vertexColors: true, map: tex, alphaTest: 0.5, transparent: true, blending: T.AdditiveBlending, depthWrite: false, fog: false }));
    s.add(this.flies);

    window.addEventListener('pointermove', this.pointer);
    window.addEventListener('resize', this.resize);
    document.addEventListener('visibilitychange', this.kick);
    this.resize();
    this.kick();
  }

  private pointer = (e: PointerEvent) => { this.mx = e.clientX / window.innerWidth - 0.5; this.my = e.clientY / window.innerHeight - 0.5; };
  private resize = () => {
    this.r.setSize(window.innerWidth, window.innerHeight, false);
    this.cam.aspect = window.innerWidth / window.innerHeight;
    this.cam.updateProjectionMatrix();
    this.draw(this.clock.getElapsedTime(), 0);
  };
  private kick = () => {
    if (!document.hidden && !this.opts.reduced && !this.raf) this.raf = requestAnimationFrame(this.loop);
    if (document.hidden) { cancelAnimationFrame(this.raf); this.raf = 0; }
  };
  private loop = () => {
    this.raf = requestAnimationFrame(this.loop);
    if (this.frame++ % 2) return;
    this.draw(this.clock.getElapsedTime(), readLevel().level);
  };

  private draw(t: number, lv: number) {
    this.px += (this.mx - this.px) * 0.04; this.py += (this.my - this.py) * 0.04;
    const scroll = Math.min(1, window.scrollY / 1600);
    this.cam.position.set(this.px * 1.2 + Math.sin(t * 0.05) * 0.4, 1.7 - this.py * 0.5 + scroll * 1.2, 7 - scroll * 2);
    this.cam.lookAt(this.px * 0.6, 2 + scroll * 0.4, -12);
    const pos = this.flies.geometry.attributes.position as T.BufferAttribute, col = this.flies.geometry.attributes.color as T.BufferAttribute;
    for (let i = 0; i < pos.count; i++) {
      const ph = this.flyPhase[i]!;
      pos.setXYZ(i, this.flyBase[i * 3]! + Math.sin(t * 0.3 + ph) * 0.8, this.flyBase[i * 3 + 1]! + Math.sin(t * 0.45 + ph * 1.3) * 0.4, this.flyBase[i * 3 + 2]! + Math.cos(t * 0.25 + ph) * 0.8);
      const b = Math.max(0, Math.sin(t * (0.6 + (ph % 1)) + ph)) ** 4 * (0.8 + lv * 1.4);
      col.setXYZ(i, 0.78 * b, 0.9 * b, 0.42 * b);
    }
    pos.needsUpdate = col.needsUpdate = true;
    this.r.render(this.scene, this.cam);
  }

  dispose() {
    cancelAnimationFrame(this.raf);
    window.removeEventListener('pointermove', this.pointer);
    window.removeEventListener('resize', this.resize);
    document.removeEventListener('visibilitychange', this.kick);
    this.scene.traverse((x) => { if (x instanceof T.Mesh || x instanceof T.Points || x instanceof T.InstancedMesh) { x.geometry.dispose(); (Array.isArray(x.material) ? x.material : [x.material]).forEach((m: T.Material) => m.dispose()); } });
    this.r.dispose();
  }
}
