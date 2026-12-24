/** VANA drawn as valleys and peaks: the A is a V turned over. */
export function Wordmark({ className = '' }: { className?: string }) {
  return (
    <svg viewBox="-1.5 -1 63 18" className={`h-[17px] w-auto overflow-visible ${className}`} fill="none" stroke="currentColor" strokeWidth={2.6} strokeLinejoin="round" strokeLinecap="round" aria-hidden>
      <path d="M0 0l6.5 16L13 0M17 16L23.5 0 30 16M35.5 16V0L46 16V0M47.5 16L54 0l6.5 16" />
    </svg>
  );
}
