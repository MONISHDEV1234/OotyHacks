import { fileURLToPath } from 'node:url';
import tailwind from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// mocks are on unless the mode is "live"; no .env file needed (they are git-ignored)
export default defineConfig(({ mode }) => ({
  define: { 'import.meta.env.VITE_MOCKS': JSON.stringify(mode === 'live' ? '0' : '1') },
  plugins: [react(), tailwind()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: { port: 5173, proxy: { '/api': 'http://localhost:8000', '/media': 'http://localhost:8000' } },
}));
