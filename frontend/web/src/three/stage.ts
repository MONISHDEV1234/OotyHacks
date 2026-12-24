// One hologram animal on a small floating island (projected from a light beam), animated by the live sound. Rings leave its mouth (or vocal sac, or wings) as it calls.
import * as T from 'three';
import { readLevel } from '@/lib/player';
import { INK } from '@/lib/buckets';
import { build, fit, type Rig } from './animals';
import { HOLO_REVEAL, HOLO_TIME, hologram, holoMaterial } from './holo';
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
  private printer: T.LineLoop;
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

    const s = this.scene;
    s.add(new T.HemisphereLight('#9fb4d6', '#1b2418', 1.1));
    const moon = new T.DirectionalLight('#e4ecff', 2.4);
    moon.position.set(-3, 7, 5);
    s.add(moon);
    const rim = new T.DirectionalLight('#ffb978', 1.1);
    rim.position.set(-4, 3, -5);
    s.add(rim, this.glow);

    // the island: a faint green hologram plinth with a few stones, a projector ring and a beam
    const plinth = new T.CylinderGeometry(2.9, 2.3, 0.6, 11, 1);
    const pos = plinth.attributes.position as T.BufferAttribute;
    for (let i = 0; i < pos.count; i++) { const k = 1 + Math.sin(i * 12.9898) * 0.06; pos.setX(i, pos.getX(i) * k); pos.setZ(i, pos.getZ(i) * k); if (pos.getY(i) < 0) pos.setY(i, pos.getY(i) - Math.abs(Math.sin(i * 7.1)) * 0.25); }
    plinth.computeVertexNormals();
    const rock = new T.Mesh(plinth, [new T.MeshStandardMaterial({ color: '#2a2f2c', flatShading: true, roughness: 1 }), new T.MeshStandardMaterial({ color: '#1d2a1a', flatShading: true, roughness: 1 }), new T.MeshStandardMaterial({ color: '#1f2421', flatShading: true })]);
    rock.position.y = -0.3;
    hologram(rock, { color: INK.brand700, order: 0, strength: 0.55 });
    s.add(rock);
    const stoneM = new T.MeshStandardMaterial({ color: '#3a3f3b', flatShading: true, roughness: 0.95 });
    for (const [x, z, r] of [[-1.7, 1.1, 0.28], [1.9, -0.9, 0.2], [-1.2, -1.6, 0.35], [2.1, 1.2, 0.14]] as const) {
      const st = new T.Mesh(new T.IcosahedronGeometry(r, 0), stoneM);
      st.position.set(x, r * 0.4, z); st.rotation.set(x, z, r); s.add(st); hologram(st, { color: INK.holo, order: 14, strength: 0.7, occlude: false });   // after the animal, so its body hides stones behind it
    }
    // grass, thinner near the centre so small animals stay visible
    const bladeG = new T.ConeGeometry(0.025, 1, 3); bladeG.translate(0, 0.5, 0);
    this.grass = new T.InstancedMesh(bladeG, holoMaterial({ color: new T.Color(INK.holo).lerp(new T.Color(INK.brand700), 0.55), fill: 0.06, rim: 0.2 }), 520);
    this.grass.renderOrder = 4;
    for (let i = 0; i < 520; i++) {
      const a = Math.random() * Math.PI * 2, d = 0.9 + Math.sqrt(Math.random()) * 1.85;
      this.blades.push({ x: Math.cos(a) * d, z: Math.sin(a) * d, h: 0.08 + Math.random() * 0.22, ph: Math.random() * 6 });
    }
    s.add(this.grass);
    const beam = new T.Mesh(new T.CylinderGeometry(1.55, 1.75, 3.2, 64, 1, true).translate(0, 1.6, 0), holoMaterial({ color: INK.holo, fill: 0.012, rim: 0.16, fade: 3.0 }));
    beam.renderOrder = 30; s.add(beam);
    const ringLine = holoMaterial({ color: INK.brand700, fill: 0.45, rim: 0, mode: 1 });
    for (const [r, n] of [[1.75, 96], [1.45, 96], [0.9, 64]] as const) {
      const ring = new T.LineLoop(new T.BufferGeometry().setFromPoints(Array.from({ length: n }, (_, i) => new T.Vector3(Math.cos(i / n * 6.283) * r, 0.015, Math.sin(i / n * 6.283) * r))), ringLine);
      ring.renderOrder = 5; s.add(ring);
    }

    // the ring that rides up the beam while a new animal is drawn
    this.printer = new T.LineLoop(new T.BufferGeometry().setFromPoints(Array.from({ length: 96 }, (_, i) => new T.Vector3(Math.cos(i / 96 * 6.283) * 1.6, 0, Math.sin(i / 96 * 6.283) * 1.6))), holoMaterial({ color: INK.brand300, fill: 0.9, rim: 0, mode: 1 }));
    this.printer.renderOrder = 31; this.printer.visible = false; s.add(this.printer);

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
      // whitish hologram; Unfamiliar / Ambiguous stay a dimmer, bucket-tinted, glitchier group shape (not an ID)
      hologram(this.rig.root, { color: sub.ghost ? new T.Color(INK.holo).lerp(new T.Color(sub.color), 0.35) : '#eef3f0', ghost: !!sub.ghost, order: 10, reveal: true });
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
    HOLO_TIME.value = t;
    if (!this.dragging && t - this.lastDrag > 2.5) {
      const want = this.az0 + Math.sin(t * 0.12) * 0.35;
      this.az += (want - this.az) * 0.02; this.el += (0.2 - this.el) * 0.02;
    }
    const R = 7.4;
    this.cam.position.set(this.target.x + R * Math.cos(this.el) * Math.cos(this.az), this.target.y + R * Math.sin(this.el), this.target.z + R * Math.cos(this.el) * Math.sin(this.az));
    this.cam.lookAt(this.target);

    if (this.holder && this.rig) {
      // drawn from the ground up in under two seconds, as if by the projector below it
      const k = Math.min(1, Math.max(0, (t - this.born) / 1.8)), y = (k < 0.5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2) * 2.7;
      HOLO_REVEAL.value = k < 1 ? y : 99;
      this.printer.visible = k > 0 && k < 1;
      this.printer.position.y = y;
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
    if (x instanceof T.Mesh || x instanceof T.Line || x instanceof T.Points) {
      x.geometry.dispose();
      (Array.isArray(x.material) ? x.material : [x.material]).forEach((m: T.Material) => m.dispose());
    }
  });
}
