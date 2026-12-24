// Hologram look for the stage animals and their island: translucent faces that glow at the rim (fresnel), a fine
// grid of surface lines, glinting points at the vertices, moving scan lines and a light band that sweeps up the body.
// A depth-only pre-pass keeps the near surface crisp; the far side and the inner parts show only as faint x-ray lines,
// and whatever was drawn behind it (island, grass, the forest page backdrop) still shows through.
import * as T from 'three';

/** One clock for every hologram material; the stage sets it each frame. */
export const HOLO_TIME = { value: 0 };
/** Height up to which the animal is already projected; the stage raises it when a new one appears. */
export const HOLO_REVEAL = { value: 99 };
const ALL = { value: 99 };

const VERT = /* glsl */ `
  varying vec3 vN; varying vec3 vV; varying vec3 vW; varying float vSeed;
  uniform float uPt;
  void main() {
    vec4 p = vec4(position, 1.0);
    vec3 n = normal;
    #ifdef USE_INSTANCING
      p = instanceMatrix * p; n = mat3(instanceMatrix) * n;
    #endif
    vec4 w = modelMatrix * p;
    vec4 mv = viewMatrix * w;
    vW = w.xyz; vN = normalize(normalMatrix * n); vV = -mv.xyz;
    vSeed = fract(sin(dot(position.xyz, vec3(12.9898, 78.233, 37.719))) * 43758.5453);
    gl_PointSize = uPt;
    gl_Position = projectionMatrix * mv;
  }`;

const FRAG = /* glsl */ `
  uniform vec3 uColor; uniform float uTime, uFill, uRim, uAlpha, uMode, uGlitch, uFade, uReveal;
  varying vec3 vN; varying vec3 vV; varying vec3 vW; varying float vSeed;
  void main() {
    if (vW.y > uReveal) discard;
    float edge = uReveal > 90.0 ? 0.0 : exp(-(uReveal - vW.y) * 9.0);   // bright where it is being drawn right now
    float fres = 0.0;
    if (uMode < 0.5) {                                         // faces: glow where the surface turns away
      float f = 1.0 - abs(dot(normalize(vN), normalize(vV)));
      fres = f * f * (0.6 + 0.4 * f);
    }
    float a = uFill + uRim * fres;
    if (uMode > 1.5) {                                         // points: round, twinkling
      vec2 c = gl_PointCoord - 0.5; if (dot(c, c) > 0.25) discard;
      a *= 0.55 + 0.45 * sin(uTime * (2.0 + vSeed * 3.0) + vSeed * 40.0);
    }
    float scan = 0.78 + 0.22 * sin(vW.y * 110.0 - uTime * 5.0);
    float sweepY = fract(uTime * 0.16) * 4.2 - 0.6;
    float sweep = exp(-pow((vW.y - sweepY) * 5.0, 2.0));
    float flick = 0.93 + 0.07 * sin(uTime * 41.0 + vW.y * 7.0);
    float glitch = uGlitch * step(0.985, fract(sin(floor(uTime * 9.0) * 91.7 + floor(vW.y * 18.0)) * 437.5));
    float top = uFade > 0.0 ? 1.0 - smoothstep(0.0, uFade, vW.y)  // a beam fades as it rises
                            : 0.55 + 0.45 * smoothstep(-0.1, 1.4, vW.y);   // a body is a little brighter away from the projector
    a = a * scan * flick * top * (1.0 + sweep * 1.6 + edge * 5.0) * (1.0 - glitch);
    gl_FragColor = vec4(uColor * (1.0 + sweep * 0.5), a * uAlpha);
  }`;

type Opts = { color: T.ColorRepresentation; fill?: number; rim?: number; alpha?: number; mode?: 0 | 1 | 2; glitch?: number; point?: number; fade?: number; depthTest?: boolean; reveal?: boolean };

export function holoMaterial(o: Opts) {
  return new T.ShaderMaterial({
    uniforms: {
      uColor: { value: new T.Color(o.color) }, uTime: HOLO_TIME, uFill: { value: o.fill ?? 0.05 }, uRim: { value: o.rim ?? 0.5 },
      uAlpha: { value: o.alpha ?? 1 }, uMode: { value: o.mode ?? 0 }, uGlitch: { value: o.glitch ?? 0 }, uPt: { value: o.point ?? 2 }, uFade: { value: o.fade ?? 0 }, uReveal: o.reveal ? HOLO_REVEAL : ALL,
    },
    vertexShader: VERT, fragmentShader: FRAG,
    transparent: true, depthWrite: false, depthTest: o.depthTest ?? true, blending: T.AdditiveBlending, side: T.DoubleSide,
  });
}

/** Depth-only copy of a surface: hides what is behind it without drawing anything. */
// (transparent, so it sorts by render order with the other hologram parts instead of drawing first and hiding them)
const occluder = () => new T.MeshBasicMaterial({ colorWrite: false, transparent: true, depthWrite: true, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });

/**
 * Turn every mesh under `root` into a hologram. `order` is the render order of its pre-pass; lines, faces and points
 * draw just after it. `ghost` (Unfamiliar / Ambiguous) is dimmer, tinted and glitchier: a group shape, not an ID.
 * A part built as a loft brings its own clean wire grid (userData.wire, .dots); any other part shows only its creases,
 * so smooth parts glow at the rim instead of showing every triangle. Lines marked userData.stroke (stripes, veins,
 * toes) glow brighter. `occlude: false` lets what is behind a part show through it (stones on the island).
 */
export function hologram(root: T.Object3D, o: { color: T.ColorRepresentation; ghost?: boolean; order?: number; strength?: number; occlude?: boolean; reveal?: boolean }) {
  const reveal = o.reveal;
  const k = (o.strength ?? 1) * (o.ghost ? 0.6 : 1), base = o.order ?? 10, glitch = o.ghost ? 0.5 : 0.12;
  const face = holoMaterial({ color: o.color, fill: 0.06 * k, rim: 0.75 * k, glitch, reveal });
  const line = holoMaterial({ color: o.color, fill: 0.3 * k, rim: 0, mode: 1, glitch, reveal });
  const stroke = holoMaterial({ color: o.color, fill: 0.62 * k, rim: 0, mode: 1, glitch, reveal });
  const xray = holoMaterial({ color: o.color, fill: 0.045 * k, rim: 0, mode: 1, glitch, depthTest: false, reveal });   // the far side, faintly
  const dots = holoMaterial({ color: o.color, fill: 0.75 * k, rim: 0, mode: 2, glitch, point: 2.2, reveal });
  const hide = o.occlude === false ? null : occluder();
  const meshes: T.Mesh[] = [], lines: T.LineSegments[] = [];
  root.traverse((x) => { if (x instanceof T.Mesh) meshes.push(x); else if (x instanceof T.LineSegments && x.userData.stroke) lines.push(x); });
  for (const s of lines) { s.material = stroke; s.renderOrder = base + 1; }
  for (const m of meshes) {
    const g = m.geometry as T.BufferGeometry;
    m.castShadow = m.receiveShadow = false; m.renderOrder = base;
    if (hide) m.material = hide; else m.visible = false;
    const wire = (m.userData.wire as T.BufferGeometry | undefined) ?? new T.EdgesGeometry(g, 28);
    const f = new T.Mesh(g, face); f.renderOrder = base + 2;
    const e = new T.LineSegments(wire, line); e.renderOrder = base + 1;
    const x = new T.LineSegments(wire, xray); x.renderOrder = base + 1;
    const d = new T.Points((m.userData.dots as T.BufferGeometry | undefined) ?? wire, dots); d.renderOrder = base + 3;
    // children of a hidden mesh would vanish with it, so a see-through part hangs its layers on its parent
    if (hide) m.add(f, e, x, d);
    else { for (const c of [f, e, x, d]) { c.position.copy(m.position); c.quaternion.copy(m.quaternion); c.scale.copy(m.scale); } m.parent?.add(f, e, x, d); }
  }
}
