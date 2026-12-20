// One animal on a small floating island, animated by the live sound. Rings leave its mouth (or vocal sac, or wings) as it calls.
import * as T from 'three';
import { readLevel } from '@/lib/player';
import { build, fit, ghost, type Rig } from './animals';
import type { Subject } from './bodyplan';

const RINGS = 14;

export class AnimalStage {
  private r: T.WebGLRenderer;
  private scene = new T.Scene();
  private cam = new T.PerspectiveCamera(30, 1, 0.1, 100);
  private target = new T.Vector3(0, 1.05, 0);
  private holder: T.Group | null = null;
  private rig: Rig | null = null;
  private born = 0;
  private rings: { m: T.Mesh; age: number }[] = [];
  private ringMat: T.MeshBasicMaterial[] = [];
  private glow = new T.PointLight('#ffffff', 0, 4, 1.5);
  private grass: T.InstancedMesh;
  private blades: { x: number; z: number; h: number; ph: number }[] = [];
  private az = 0.95; private el = 0.2; private az0 = 0.95; private dragging = false; private lastDrag = -1e9;
  private raf = 0; private visible = true; private lastSpawn = 0; private clock = { t0: performance.now(), getElapsedTime: () => (performance.now() - this.clock.t0) / 1000 };
  private subject: Subject | null = null;
  private ro: ResizeObserver; private io: IntersectionObserver;
  private dummy = new T.Object3D(); private tmp = new T.Vector3();

  constructor(private canvas: HTMLCanvasElement, private opts: { reduced: boolean; isActive: () => boolean }) {
    this.r = new T.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'high-performance' });
    this.r.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    this.r.shadowMap.enabled = true;
    this.r.shadowMap.type = T.PCFShadowMap;
    this.r.toneMapping = T.ACESFilmicToneMapping;

    const s = this.scene;
    s.add(new T.HemisphereLight('#9fb4d6', '#1b2418', 1.1));
    const moon = new T.DirectionalLight('#e4ecff', 2.4);
    moon.position.set(-3, 7, 5); moon.castShadow = true;
    moon.shadow.mapSize.set(1024, 1024);
    Object.assign(moon.shadow.camera, { left: -4, right: 4, top: 4, bottom: -4, near: 1, far: 20 });
    moon.shadow.bias = -0.0008;
    s.add(moon);
    const rim = new T.DirectionalLight('#ffb978', 1.1);
    rim.position.set(-4, 3, -5);
    s.add(rim, this.glow);

    // the island: a mossy low-poly plinth with a few stones
    const plinth = new T.CylinderGeometry(2.9, 2.3, 0.6, 11, 1);
    const pos = plinth.attributes.position as T.BufferAttribute;
    for (let i = 0; i < pos.count; i++) { const k = 1 + Math.sin(i * 12.9898) * 0.06; pos.setX(i, pos.getX(i) * k); pos.setZ(i, pos.getZ(i) * k); if (pos.getY(i) < 0) pos.setY(i, pos.getY(i) - Math.abs(Math.sin(i * 7.1)) * 0.25); }
    plinth.computeVertexNormals();
    const rock = new T.Mesh(plinth, [new T.MeshStandardMaterial({ color: '#2a2f2c', flatShading: true, roughness: 1 }), new T.MeshStandardMaterial({ color: '#1d2a1a', flatShading: true, roughness: 1 }), new T.MeshStandardMaterial({ color: '#1f2421', flatShading: true })]);
    rock.position.y = -0.3; rock.receiveShadow = true;
    s.add(rock);
    const stoneM = new T.MeshStandardMaterial({ color: '#3a3f3b', flatShading: true, roughness: 0.95 });
    for (const [x, z, r] of [[-1.7, 1.1, 0.28], [1.9, -0.9, 0.2], [-1.2, -1.6, 0.35], [2.1, 1.2, 0.14]] as const) {
      const st = new T.Mesh(new T.IcosahedronGeometry(r, 0), stoneM);
      st.position.set(x, r * 0.4, z); st.rotation.set(x, z, r); st.castShadow = st.receiveShadow = true; s.add(st);
    }
    // grass, thinner near the centre so small animals stay visible
    const bladeG = new T.ConeGeometry(0.025, 1, 3); bladeG.translate(0, 0.5, 0);
    this.grass = new T.InstancedMesh(bladeG, new T.MeshStandardMaterial({ flatShading: true, roughness: 1 }), 520);
    const c = new T.Color();
    for (let i = 0; i < 520; i++) {
      const a = Math.random() * Math.PI * 2, d = 0.9 + Math.sqrt(Math.random()) * 1.85;
      this.blades.push({ x: Math.cos(a) * d, z: Math.sin(a) * d, h: 0.08 + Math.random() * 0.22, ph: Math.random() * 6 });
      this.grass.setColorAt(i, c.setHSL(0.27 + Math.random() * 0.06, 0.35, 0.12 + Math.random() * 0.1));
    }
    this.grass.receiveShadow = true;
    s.add(this.grass);

    for (let i = 0; i < RINGS; i++) {
      const m = new T.MeshBasicMaterial({ color: '#ffffff', transparent: true, opacity: 0, depthWrite: false });
      const ring = new T.Mesh(new T.TorusGeometry(1, 0.012, 6, 72), m);
      ring.visible = false;
      this.ringMat.push(m); this.rings.push({ m: ring, age: 9 }); s.add(ring);
    }

    canvas.addEventListener('pointerdown', this.down);
    window.addEventListener('pointermove', this.move);
    window.addEventListener('pointerup', this.up);
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(canvas);
    this.io = new IntersectionObserver(([e]) => { this.visible = !!e?.isIntersecting; this.kick(); });
    this.io.observe(canvas);
    document.addEventListener('visibilitychange', this.kick);
    this.resize();
    this.kick();
  }

  setSubject(sub: Subject | null) {
    if (sub && this.subject && sub.plan === this.subject.plan && sub.ghost === this.subject.ghost && sub.color === this.subject.color) return;
    this.subject = sub;
    if (this.holder) { this.scene.remove(this.holder); dispose(this.holder); this.holder = null; this.rig = null; }
    this.ringMat.forEach((m) => m.color.set(sub?.color ?? '#9aa3ad'));
    this.glow.color.set(sub?.color ?? '#9aa3ad');
    if (sub?.plan) {
      this.rig = build(sub.plan);
      if (sub.ghost) ghost(this.rig.root);
      this.holder = fit(this.rig);
      this.scene.add(this.holder);
    }
    // no rise-in under reduced motion: show the finished pose at once
    this.born = this.opts.reduced ? -10 : this.clock.getElapsedTime();
    this.kick();
  }

  private down = (e: PointerEvent) => { this.dragging = true; this.canvas.setPointerCapture?.(e.pointerId); };
  private move = (e: PointerEvent) => {
    if (!this.dragging) return;
    this.az -= e.movementX * 0.008;
    this.el = Math.min(0.7, Math.max(0.02, this.el + e.movementY * 0.004));
    this.lastDrag = this.clock.getElapsedTime();
    if (this.opts.reduced) this.render(this.clock.getElapsedTime(), 0, 0);
  };
  private up = () => { this.dragging = false; };

  private resize() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    if (!w || !h) return;
    this.r.setSize(w, h, false);
    this.cam.aspect = w / h;
    this.cam.fov = w / h < 1.1 ? 38 : 30;
    this.cam.updateProjectionMatrix();
    if (this.opts.reduced || !this.raf) this.render(this.clock.getElapsedTime(), 0, 0);
  }

  private kick = () => {
    const run = this.visible && !document.hidden && !this.opts.reduced;
    if (run && !this.raf) this.raf = requestAnimationFrame(this.loop);
    if (!run) { cancelAnimationFrame(this.raf); this.raf = 0; this.render(this.clock.getElapsedTime(), 0, 0); }
  };

  private loop = () => {
    const t = this.clock.getElapsedTime();
    const { level, high } = this.opts.isActive() ? readLevel() : { level: 0, high: 0 };
    this.render(t, level, high);
    this.raf = requestAnimationFrame(this.loop);
  };

  private render(t: number, lv: number, hi: number) {
    if (!this.dragging && t - this.lastDrag > 2.5) {
      const want = this.az0 + Math.sin(t * 0.12) * 0.35;
      this.az += (want - this.az) * 0.02; this.el += (0.2 - this.el) * 0.02;
    }
    const R = 7.4;
    this.cam.position.set(this.target.x + R * Math.cos(this.el) * Math.cos(this.az), this.target.y + R * Math.sin(this.el), this.target.z + R * Math.cos(this.el) * Math.sin(this.az));
    this.cam.lookAt(this.target);

    if (this.holder && this.rig) {
      const k = Math.min(1, (t - this.born) / 0.7), e = 1 - (1 - k) ** 3;
      this.holder.scale.setScalar((this.holder.userData.s ??= this.holder.scale.x) * (0.6 + 0.4 * e));
      this.holder.position.y = (1 - e) * -0.4;
      this.rig.update(t, lv, hi);
    }
    // grass leans in the breeze and away from a loud call
    this.blades.forEach((b, i) => {
      const push = lv * 0.35 * Math.max(0, 1 - Math.hypot(b.x, b.z) / 3);
      this.dummy.position.set(b.x, 0, b.z);
      this.dummy.rotation.set(Math.sin(t * 1.3 + b.ph) * 0.12 + (b.z / 3) * push, 0, -Math.sin(t * 1.1 + b.ph) * 0.1 - (b.x / 3) * push);
      this.dummy.scale.set(1, b.h, 1);
      this.dummy.updateMatrix();
      this.grass.setMatrixAt(i, this.dummy.matrix);
    });
    this.grass.instanceMatrix.needsUpdate = true;

    // sound leaves the body as rings, as often and as bright as the live level
    const origin = this.tmp;
    if (this.rig) this.rig.mouth.getWorldPosition(origin); else origin.set(0, 1.1, 0);
    this.glow.position.copy(origin);
    this.glow.intensity = lv * 6;
    const gap = 0.32 - lv * 0.22;
    if (lv > 0.08 && t - this.lastSpawn > gap) {
      const free = this.rings.find((r) => r.age >= 1);
      if (free) { free.age = 0; free.m.position.copy(origin); free.m.userData.peak = 0.35 + lv * 0.65; this.lastSpawn = t; }
    }
    for (const r of this.rings) {
      if (r.age >= 1) { r.m.visible = false; continue; }
      r.age += 1 / 75;
      r.m.visible = true;
      r.m.quaternion.copy(this.cam.quaternion);
      r.m.scale.setScalar(0.12 + r.age * 1.9);
      (r.m.material as T.MeshBasicMaterial).opacity = (1 - r.age) ** 1.5 * (r.m.userData.peak as number);
    }
    this.r.render(this.scene, this.cam);
  }

  dispose() {
    cancelAnimationFrame(this.raf);
    this.ro.disconnect(); this.io.disconnect();
    this.canvas.removeEventListener('pointerdown', this.down);
    window.removeEventListener('pointermove', this.move);
    window.removeEventListener('pointerup', this.up);
    document.removeEventListener('visibilitychange', this.kick);
    dispose(this.scene);
    this.r.dispose();
  }
}

function dispose(o: T.Object3D) {
  o.traverse((x) => {
    if (x instanceof T.Mesh || x instanceof T.InstancedMesh || x instanceof T.Points) {
      x.geometry.dispose();
      (Array.isArray(x.material) ? x.material : [x.material]).forEach((m: T.Material) => m.dispose());
    }
  });
}
