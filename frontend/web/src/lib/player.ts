// One audio element for the whole app (doc 03: any clip plays through it).
import { create } from 'zustand';
import { api } from './api';

export const audio = new Audio();
const blobs = new Map<string, string>();
async function source(url: string) {
  if (!blobs.has(url)) blobs.set(url, URL.createObjectURL(await api.blob(url)));
  return blobs.get(url)!;
}

interface PlayerState {
  url: string | null; label: string; playing: boolean; time: number; duration: number; rate: number;
  loop: [number, number] | null;
  load: (url: string, label: string) => Promise<void>;
  toggle: (url: string, label: string) => Promise<void>;
  play: (url: string, label: string, from?: number) => Promise<void>;
  seek: (t: number) => void; setRate: (r: number) => void; setLoop: (l: [number, number] | null) => void; stop: () => void;
}

export const usePlayer = create<PlayerState>((set, get) => ({
  url: null, label: '', playing: false, time: 0, duration: 0, rate: 1, loop: null,
  load: async (url, label) => {
    if (get().url === url) return;
    set({ url, label, time: 0, loop: null });
    const src = await source(url);
    if (get().url !== url) return;
    audio.src = src;
    audio.playbackRate = get().rate;
  },
  play: async (url, label, from) => {
    await get().load(url, label);
    if (get().url !== url) return;
    audio.src ||= await source(url);
    if (from !== undefined) audio.currentTime = from;
    await audio.play().catch(() => undefined); // autoplay may be blocked until the first gesture
  },
  toggle: async (url, label) => {
    if (get().url === url && !audio.paused) audio.pause();
    else await get().play(url, label);
  },
  seek: (t) => { audio.currentTime = t; set({ time: t }); },
  setRate: (rate) => { audio.playbackRate = rate; set({ rate }); },
  setLoop: (loop) => set({ loop }),
  stop: () => { audio.pause(); audio.removeAttribute('src'); set({ url: null, playing: false, time: 0, loop: null }); },
}));

let raf = 0;
const tick = () => {
  const { loop } = usePlayer.getState();
  if (loop && audio.currentTime >= loop[1]) audio.currentTime = loop[0];
  usePlayer.setState({ time: audio.currentTime });
  if (!audio.paused) raf = requestAnimationFrame(tick);
};
audio.addEventListener('play', () => { usePlayer.setState({ playing: true }); cancelAnimationFrame(raf); tick(); });
audio.addEventListener('pause', () => usePlayer.setState({ playing: false, time: audio.currentTime }));
audio.addEventListener('loadedmetadata', () => usePlayer.setState({ duration: audio.duration }));

// Live loudness of whatever the shared player is playing, for the 3D stage.
// The audio graph is created on the first user gesture, so the browser lets it run.
let analyser: AnalyserNode | null = null;
let wave: Float32Array<ArrayBuffer> | null = null, bins: Uint8Array<ArrayBuffer> | null = null;
let peak = 0.05, env = 0, envHi = 0;
function initAnalyser() {
  if (analyser || typeof AudioContext === 'undefined') return;
  try {
    const ctx = new AudioContext();
    const src = ctx.createMediaElementSource(audio);
    analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    analyser.smoothingTimeConstant = 0.5;
    src.connect(analyser);
    analyser.connect(ctx.destination);
    wave = new Float32Array(analyser.fftSize);
    bins = new Uint8Array(analyser.frequencyBinCount);
    audio.addEventListener('play', () => void ctx.resume());
  } catch { analyser = null; }
}
if (typeof window !== 'undefined') {
  for (const ev of ['pointerdown', 'keydown'] as const) window.addEventListener(ev, initAnalyser, { once: true, capture: true });
}

/** 0–1 envelope of the current sound (`level`) and of its upper band above ~3 kHz (`high`). Zero when silent. */
let cached = { level: 0, high: 0 }, cachedAt = 0;
export function readLevel(): { level: number; high: number } {
  const now = performance.now();
  if (now - cachedAt < 8) return cached;
  cachedAt = now;
  cached = measure();
  return cached;
}
function measure(): { level: number; high: number } {
  if (!analyser || !wave || !bins || audio.paused) { env *= 0.9; envHi *= 0.9; return { level: env, high: envHi }; }
  analyser.getFloatTimeDomainData(wave);
  let sum = 0;
  for (const v of wave) sum += v * v;
  const rms = Math.sqrt(sum / wave.length);
  peak = Math.max(rms, peak * 0.997, 0.02);
  const lv = Math.min(1, Math.max(0, (rms / peak - 0.12) / 0.88)) ** 1.3;
  analyser.getByteFrequencyData(bins);
  const cut = Math.floor(bins.length * (3000 / (analyser.context.sampleRate / 2)));
  let lo = 0, hi = 0;
  bins.forEach((b, i) => { if (i < cut) lo += b; else hi += b; });
  const share = hi / Math.max(1, lo + hi);
  env = lv > env ? lv : env * 0.86 + lv * 0.14;
  envHi = Math.max(share * env * 1.6, envHi * 0.86);
  return { level: env, high: Math.min(1, envHi) };
}
