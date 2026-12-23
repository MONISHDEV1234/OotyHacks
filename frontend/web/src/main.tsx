import '@fontsource-variable/schibsted-grotesk/wght.css';
import '@fontsource/ibm-plex-mono/400.css';
import '@fontsource/ibm-plex-mono/600.css';
import '@fontsource/noto-sans-tamil/400.css';
import '@fontsource/noto-sans-tamil/600.css';
import './styles/app.css';
import './i18n';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StrictMode, type ComponentType } from 'react';
import { createRoot } from 'react-dom/client';
import { createBrowserRouter, RouterProvider } from 'react-router';
import Shell from './app/Shell';

const lazy = (load: () => Promise<{ default: ComponentType }>) => () => load().then((m) => ({ Component: m.default }));
const router = createBrowserRouter([
  {
    element: <Shell />,
    hydrateFallbackElement: <div className="p-10 font-mono text-ink-2">Shola…</div>,
    children: [
      { path: '/', lazy: lazy(() => import('./features/overview/Overview')) },
      { path: '/feed', lazy: lazy(() => import('./features/feed/Feed')) },
      { path: '/obs/:id', lazy: lazy(() => import('./features/observation/Observation')) },
      { path: '/discover/:cid?', lazy: lazy(() => import('./features/discover/Discover')) },
      { path: '/inbox', lazy: lazy(() => import('./features/inbox/Inbox')) },
      { path: '/soundscapes', lazy: lazy(() => import('./features/soundscape/Soundscape')) },
      { path: '/soundscape/:id', lazy: lazy(() => import('./features/soundscape/Soundscape')) },
      { path: '/analyze', lazy: lazy(() => import('./features/analyze/Analyze')) },
      { path: '/ecology', lazy: lazy(() => import('./features/ecology/Ecology')) },
      { path: '/ghost', lazy: lazy(() => import('./features/ghost/Ghost')) },
      { path: '/data', lazy: lazy(() => import('./features/data-health/DataHealth')) },
      { path: '/trust', lazy: lazy(() => import('./features/trust/Trust')) },
    ],
  },
]);
const client = new QueryClient({ defaultOptions: { queries: { staleTime: 60_000, retry: 1 } } });

async function start() {
  if (import.meta.env.VITE_MOCKS === '1') {
    await (await import('./mocks/browser')).startMocks();
    // A hard reload (Ctrl+Shift+R) skips the mock service worker, so every request would go to the
    // missing backend. Reload once normally to hand the page back to the worker.
    if (!navigator.serviceWorker?.controller && !sessionStorage.getItem('mock-reload')) {
      sessionStorage.setItem('mock-reload', '1');
      location.reload();
      return;
    }
    sessionStorage.removeItem('mock-reload');
  }
  createRoot(document.getElementById('root')!).render(
    <StrictMode><QueryClientProvider client={client}><RouterProvider router={router} /></QueryClientProvider></StrictMode>,
  );
}
void start();
