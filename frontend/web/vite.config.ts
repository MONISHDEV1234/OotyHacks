import { fileURLToPath } from 'node:url';
import tailwind from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// Mocks are on unless the mode is "live" (real API) or "offline" (exported copy, no API at all: `make snapshot`).
// No .env file needed (they are git-ignored).
export default defineConfig(({ mode }) => ({
  define: {
    'import.meta.env.VITE_MOCKS': JSON.stringify(mode === 'live' || mode === 'offline' ? '0' : '1'),
    'import.meta.env.VITE_OFFLINE': JSON.stringify(mode === 'offline' ? '1' : '0'),
  },
  build: { outDir: mode === 'offline' ? 'dist-offline' : 'dist' },
  plugins: [react(), tailwind()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: { port: 5173, proxy: { '/api': 'http://localhost:8000', '/media': 'http://localhost:8000' } },
}));
