import { Component, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

export const Skeleton = ({ className = 'h-24' }: { className?: string }) => <div className={`skeleton rounded-card ${className}`} aria-busy="true" />;

export const EmptyState = ({ title, hint }: { title: string; hint?: string }) => (
  <div className="card grid justify-items-center px-6 py-14 text-center">
    <span aria-hidden className="mb-5 flex h-7 items-end gap-1">{[0.35, 0.7, 1, 0.55, 0.25].map((h, i) => <span key={i} className="w-1 rounded-full bg-axis" style={{ height: `${h * 100}%` }} />)}</span>
    <p className="text-lg font-semibold tracking-[-0.015em]">{title}</p>
    {hint && <p className="mt-1.5 max-w-md text-ink-2">{hint}</p>}
  </div>
);

export function PanelError({ message, onRetry }: { message?: string; onRetry?: () => void }) {
  const { t } = useTranslation();
  return (
    <div role="alert" className="rounded-card border border-status-critical/50 bg-status-critical/8 p-5">
      <p className="font-medium">{t('state.error')}</p>
      {message && <p className="mt-1 text-ink-2">{message}</p>}
      {onRetry && <button className="btn mt-3" onClick={onRetry}>{t('state.retry')}</button>}
    </div>
  );
}

export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  render() {
    return this.state.error ? <PanelError message={this.state.error.message} onRetry={() => this.setState({ error: null })} /> : this.props.children;
  }
}

/** Loading / error wrapper for a query result. */
export function Query<T>({ q, children, fallback }: { q: { data?: T; error: Error | null; refetch: () => unknown }; children: (data: T) => ReactNode; fallback?: ReactNode }) {
  if (q.error) return <PanelError message={q.error.message} onRetry={() => void q.refetch()} />;
  if (q.data === undefined) return fallback ?? <Skeleton className="h-64" />;
  return <>{children(q.data)}</>;
}
