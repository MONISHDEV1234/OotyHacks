// The only module that talks to the network. Relative paths only: /api/* and /media/*.
async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { error?: { message?: string } } | null;
    throw new ApiError(res.status, body?.error?.message ?? res.statusText);
  }
  return (await res.json()) as T;
}
export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}
/** QA hook (mock builds only): ?state=loading|empty|error forces that state on every query. */
function forced<T>(real: () => Promise<T>): Promise<T> {
  const state = import.meta.env.VITE_MOCKS === '1' ? new URLSearchParams(window.location.search).get('state') : null;
  if (state === 'loading') return new Promise<T>(() => undefined);
  if (state === 'error') return Promise.reject(new ApiError(500, 'Forced error state'));
  if (state !== 'empty') return real();
  return real().then((data) => {
    if (Array.isArray(data)) return [] as T;
    if (data && typeof data === 'object' && 'items' in data) return { items: [], next_cursor: null, total: 0 } as T;
    return data;
  });
}

export const api = {
  get: <T>(path: string) => forced(() => fetch(`/api${path}`).then((r) => json<T>(r))),
  /** Server-sent events read through fetch, so mocks and the real API behave the same. */
  async events<T>(path: string, on: (event: T) => void, signal?: AbortSignal) {
    const res = await fetch(`/api${path}`, { signal });
    if (!res.ok || !res.body) throw new ApiError(res.status, res.statusText);
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return;
      buffer += value.replace(/\r/g, '');
      const blocks = buffer.split('\n\n');
      buffer = blocks.pop()!;
      for (const block of blocks) {
        const data = block.split('\n').filter((l) => l.startsWith('data:')).map((l) => l.slice(5).trim()).join('\n');
        if (data) on(JSON.parse(data) as T);
      }
    }
  },
  patch: <T>(path: string, body: unknown) =>
    fetch(`/api${path}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then((r) => json<T>(r)),
  post: <T>(path: string, body: unknown) =>
    fetch(`/api${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then((r) => json<T>(r)),
  upload: <T>(path: string, form: FormData) => fetch(`/api${path}`, { method: 'POST', body: form }).then((r) => json<T>(r)),
  blob: (url: string) => fetch(url).then((r) => (r.ok ? r.blob() : Promise.reject(new ApiError(r.status, r.statusText)))),
};
