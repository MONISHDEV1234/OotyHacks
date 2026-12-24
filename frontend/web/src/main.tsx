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
import { createBrowserRouter, redirect, RouterProvider } from 'react-router';
import NotFound from './app/NotFound';
import Shell from './app/Shell';

// Each page's code, loaded on first visit and warmed in the background once the first page is up.
const PAGES = {
  home: () => import('./features/home/Home'),
  observations: () => import('./features/observations/Observations'),
  sites: () => import('./features/sites/Sites'),
  feed: () => import('./features/feed/Feed'),
  observation: () => import('./features/observation/Observation'),
  discover: () => import('./features/discover/Discover'),
  inbox: () => import('./features/inbox/Inbox'),
  soundscape: () => import('./features/soundscape/Soundscape'),
  analyze: () => import('./features/analyze/Analyze'),
  ecology: () => import('./features/ecology/Ecology'),
  ghost: () => import('./features/ghost/Ghost'),
  data: () => import('./features/data-health/DataHealth'),
  trust: () => import('./features/trust/Trust'),
};
const lazy = (load: () => Promise<{ default: ComponentType }>) => () => load().then((m) => ({ Component: m.default }));
const router = createBrowserRouter([
  {
    element: <Shell />,
    hydrateFallbackElement: <div className="p-10 font-mono text-ink-2">VANA…</div>,
    children: [
      { path: '/', lazy: lazy(PAGES.home) },
      { path: '/observations', lazy: lazy(PAGES.observations) },
      { path: '/sites', lazy: lazy(PAGES.sites) },
      { path: '/overview', loader: () => redirect('/observations') }, // old address
      { path: '/feed', lazy: lazy(PAGES.feed) },
      { path: '/obs/:id', lazy: lazy(PAGES.observation) },
      { path: '/discover/:cid?', lazy: lazy(PAGES.discover) },
      { path: '/inbox', lazy: lazy(PAGES.inbox) },
      { path: '/soundscapes', lazy: lazy(PAGES.soundscape) },
      { path: '/soundscape/:id', lazy: lazy(PAGES.soundscape) },
      { path: '/analyze', lazy: lazy(PAGES.analyze) },
      { path: '/ecology', lazy: lazy(PAGES.ecology) },
      { path: '/ghost', lazy: lazy(PAGES.ghost) },
      { path: '/data', lazy: lazy(PAGES.data) },
      { path: '/trust', lazy: lazy(PAGES.trust) },
      { path: '*', element: <NotFound /> },
    ],
  },
]);
/** Download every page's code when the browser is idle, so a click never waits for it. */
function warmPages() {
  const all = () => Object.values(PAGES).forEach((load) => void load().catch(() => undefined));
  if ('requestIdleCallback' in window) window.requestIdleCallback(all, { timeout: 4000 });
  else setTimeout(all, 1500);
}
const client = new QueryClient({
  // The API is on this laptop, so it answers without the internet. The default would pause every request when the Wi-Fi is off.
  defaultOptions: { queries: { staleTime: 60_000, retry: 1, networkMode: 'always' }, mutations: { networkMode: 'always' } },
});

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
  warmPages();
}
void start();
