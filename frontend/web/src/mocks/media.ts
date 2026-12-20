// The mock "backend" renders media in the browser: audio is synthesised, and the spectrogram is computed
// from that same signal, so regions, playhead and sound agree. Nothing here is a real recording.
import { DEFAULT_SPEC, freqToY, mel, melInv } from '@/lib/mel';
import type { Region } from '@/lib/types';
import { rng } from './rng';

export const SR = 32000;
export interface Call { t0: number; len: number; f: number; sweep: number; pulse: number; gain: number }
export interface Scene { seed: number; duration: number; calls: Call[]; ambience: 'forest' | 'rain' | 'wind' }

export const regionOf = (c: Call, label = 'call', score = 0.9): Region => ({
  t0: c.t0, t1: c.t0 + c.len,
  f0: Math.max(80, Math.min(c.f, c.f + c.sweep) * 0.8), f1: Math.min(15500, Math.max(c.f, c.f + c.sweep) * 1.25),
  label, score,
});

/** `from`/`to` in seconds select a window; `isolated` drops the ambience. */
export function synth(scene: Scene, from = 0, to = scene.duration, sr = SR, isolated = false): Float32Array {
  const out = new Float32Array(Math.round((to - from) * sr));
  if (!isolated) {
    const r = rng(scene.seed * 31 + Math.round(from));
    let low = 0, low2 = 0, drop = 0;
    for (let i = 0; i < out.length; i++) {
      const white = r.next() * 2 - 1;
      low += (white - low) * 0.02;
      low2 += (white - low2) * 0.25;
      if (scene.ambience === 'rain') {
        if (r.next() < 0.0018) drop = 0.5 * r.next();
        drop *= 0.992;
        out[i] = (white - low2) * 0.11 + white * drop * 0.35;
      } else if (scene.ambience === 'wind') {
        out[i] = low * (0.9 + 0.7 * Math.sin((from + i / sr) * 1.7));
      } else out[i] = low * 0.12 + white * 0.006;
    }
  }
  for (const c of scene.calls) {
    const a = Math.max(0, Math.floor((c.t0 - from) * sr));
    const b = Math.min(out.length, Math.floor((c.t0 + c.len - from) * sr));
    for (let i = a; i < b; i++) {
      const t = from + i / sr - c.t0;
      const x = t / c.len;
      const env = Math.sin(Math.PI * Math.min(1, Math.max(0, x))) ** 0.6;
      const pulse = c.pulse ? Math.max(0, Math.sin(2 * Math.PI * c.pulse * t)) ** 2 : 1;
      const phase = 2 * Math.PI * (c.f * t + (c.sweep * t * t) / (2 * c.len));
      out[i]! += c.gain * env * pulse * (Math.sin(phase) + 0.35 * Math.sin(2 * phase));
    }
  }
  return out;
}

export function wav(samples: Float32Array, sr = SR): Blob {
  const buf = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const str = (o: number, v: string) => { for (let i = 0; i < v.length; i++) buf.setUint8(o + i, v.charCodeAt(i)); };
  str(0, 'RIFF'); buf.setUint32(4, 36 + samples.length * 2, true); str(8, 'WAVEfmt ');
  buf.setUint32(16, 16, true); buf.setUint16(20, 1, true); buf.setUint16(22, 1, true);
  buf.setUint32(24, sr, true); buf.setUint32(28, sr * 2, true); buf.setUint16(32, 2, true); buf.setUint16(34, 16, true);
  str(36, 'data'); buf.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) buf.setInt16(44 + i * 2, Math.max(-1, Math.min(1, samples[i]!)) * 32767, true);
  return new Blob([buf], { type: 'audio/wav' });
}

function fft(re: Float32Array, im: Float32Array) {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) { [re[i], re[j]] = [re[j]!, re[i]!]; [im[i], im[j]] = [im[j]!, im[i]!]; }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = (-2 * Math.PI) / len, wr = Math.cos(ang), wi = Math.sin(ang);
    for (let i = 0; i < n; i += len) {
      let cr = 1, ci = 0;
      for (let k = 0; k < len / 2; k++) {
        const a = i + k, b = a + len / 2;
        const tr = re[b]! * cr - im[b]! * ci, ti = re[b]! * ci + im[b]! * cr;
        re[b] = re[a]! - tr; im[b] = im[a]! - ti; re[a]! += tr; im[a]! += ti;
        [cr, ci] = [cr * wr - ci * wi, cr * wi + ci * wr];
      }
    }
  }
}

const MAGMA = [[0, 0, 4], [28, 16, 68], [79, 18, 123], [129, 37, 129], [181, 54, 122], [229, 80, 100], [251, 135, 97], [254, 194, 135], [252, 253, 191]];
function magma(v: number): number[] {
  const x = Math.min(0.999, Math.max(0, v)) * (MAGMA.length - 1), i = Math.floor(x), f = x - i;
  return MAGMA[i]!.map((c, k) => c + (MAGMA[i + 1]![k]! - c) * f);
}

export async function spectrogram(samples: Float32Array, sr = SR): Promise<Blob> {
  const { px_per_s, height_px: H, f_min, f_max } = DEFAULT_SPEC;
  const W = Math.round((samples.length / sr) * px_per_s), N = 1024, hop = sr / px_per_s;
  const canvas = new OffscreenCanvas(W, H);
  const ctx = canvas.getContext('2d')!;
  const img = ctx.createImageData(W, H);
  const win = Float32Array.from({ length: N }, (_, i) => 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / (N - 1)));
  const bins = Array.from({ length: H }, (_, y) =>
    (melInv(mel(f_min) + (1 - (y + 0.5) / H) * (mel(f_max) - mel(f_min))) * N) / sr);
  const re = new Float32Array(N), im = new Float32Array(N), power = new Float32Array(N / 2);
  for (let x = 0; x < W; x++) {
    const start = Math.round(x * hop - N / 2);
    for (let i = 0; i < N; i++) { re[i] = (samples[start + i] ?? 0) * win[i]!; im[i] = 0; }
    fft(re, im);
    for (let k = 0; k < N / 2; k++) power[k] = re[k]! ** 2 + im[k]! ** 2;
    for (let y = 0; y < H; y++) {
      const b = bins[y]!, i = Math.floor(b), p = power[i]! + (power[i + 1]! - power[i]!) * (b - i);
      const [r, g, bl] = magma((10 * Math.log10(p + 1e-6) + 22) / 62);
      const o = (y * W + x) * 4;
      img.data[o] = r!; img.data[o + 1] = g!; img.data[o + 2] = bl!; img.data[o + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);
  return canvas.convertToBlob({ type: 'image/webp', quality: 0.85 });
}

/** Same size as the spectrogram; alpha = importance. */
export async function attribution(duration: number, regions: Region[]): Promise<Blob> {
  const { px_per_s, height_px: H } = DEFAULT_SPEC;
  const canvas = new OffscreenCanvas(Math.round(duration * px_per_s), H);
  const ctx = canvas.getContext('2d')!;
  for (const r of regions) {
    const x = r.t0 * px_per_s, w = (r.t1 - r.t0) * px_per_s, y = freqToY(r.f1, DEFAULT_SPEC), h = freqToY(r.f0, DEFAULT_SPEC) - y;
    const g = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
    g.addColorStop(0, 'rgba(255,255,255,.75)'); g.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.save(); ctx.translate(x + w / 2, y + h / 2); ctx.scale(w * 0.7, h * 0.8);
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(0, 0, 1, 0, 7); ctx.fill(); ctx.restore();
  }
  return canvas.convertToBlob({ type: 'image/png' });
}

const SHAPES = {
  mammal: 'M-190 20 C-180 -60 -90 -80 20 -70 C70 -68 100 -90 120 -130 L140 -170 L152 -135 L180 -150 L175 -112 C215 -95 225 -60 185 -50 C150 -44 135 -20 125 10 L120 120 L95 120 L85 30 C40 45 -40 45 -80 32 L-95 120 L-122 120 L-128 25 C-160 40 -172 90 -185 100 C-195 70 -195 45 -190 20Z',
  reptile: 'M-230 40 C-150 45 -110 0 -40 -10 C20 -30 80 -25 130 -55 C165 -75 210 -60 215 -35 C190 -18 165 -20 140 -8 C130 20 150 50 175 60 L140 62 C120 45 105 30 95 15 C50 30 10 30 -30 25 C-40 45 -30 62 -5 72 L-45 72 C-65 55 -75 40 -80 25 C-130 30 -160 65 -235 55Z',
  amphibian: 'M-120 60 C-150 0 -90 -40 -20 -45 C10 -80 60 -90 80 -60 C130 -55 150 -20 130 5 C110 30 80 35 60 40 L95 85 L50 80 L20 45 C-10 55 -40 55 -60 45 C-70 70 -100 95 -150 90 L-110 72 L-150 55 C-140 40 -130 50 -120 60Z',
  insect: 'M-60 0 C-30 -30 30 -30 60 0 C30 30 -30 30 -60 0Z',
};
export type Shape = keyof typeof SHAPES;
export function frameBox(seed: number) {
  const r = rng(seed);
  const s = r.range(0.75, 1.25), cx = r.range(420, 860), cy = r.range(480, 650);
  return { x: Math.round(cx - 240 * s), y: Math.round(cy - 180 * s), w: Math.round(480 * s), h: Math.round(310 * s), s, cx, cy };
}
export function frame(seed: number, shape: Shape | null, ir: boolean): string {
  const r = rng(seed * 7);
  const b = frameBox(seed);
  const [sky, ground] = ir ? ['#3a3a3a', '#161616'] : ['#5d7d6c', '#1d2b1f'];
  const blades = Array.from({ length: 130 }, () => {
    const x = r.range(0, 1280), y = r.range(620, 960), h = r.range(30, 170);
    return `<path d="M${x} ${y}q${r.range(-30, 30)} ${-h / 2} ${r.range(-45, 45)} ${-h}" stroke="${ir ? '#6b6b6b' : '#5b7a4a'}" stroke-width="${r.range(2, 6)}" fill="none" opacity="${r.range(0.25, 0.8)}"/>`;
  }).join('');
  const trunks = Array.from({ length: 7 }, () => `<rect x="${r.range(0, 1240)}" y="0" width="${r.range(14, 70)}" height="${r.range(560, 720)}" fill="${ir ? '#0d0d0d' : '#16231a'}" opacity="${r.range(0.35, 0.8)}"/>`).join('');
  const animal = shape ? `<g transform="translate(${b.cx} ${b.cy}) scale(${b.s})"><path d="${SHAPES[shape]}" fill="${ir ? '#d9d9d9' : '#8b6b4a'}" opacity=".92"/></g>` : '';
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 960" width="1280" height="960"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${sky}"/><stop offset="1" stop-color="${ground}"/></linearGradient></defs><rect width="1280" height="960" fill="url(#g)"/>${trunks}${animal}${blades}<text x="40" y="920" font-family="monospace" font-size="30" fill="#fff" opacity=".85">CAM ${String(seed % 40).padStart(2, '0')} · MOCK</text><text x="640" y="500" text-anchor="middle" font-family="sans-serif" font-size="190" font-weight="700" fill="#fff" opacity=".09">MOCK</text></svg>`;
}
